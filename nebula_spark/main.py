import sys
import time
import signal

from nebula_spark.logger import log
from nebula_spark.state import state
from nebula_spark import config
from nebula_spark import sensor
from nebula_spark.processor import Processor
from nebula_spark import actuator

def _print_exit_summary() -> None:
    current = state.get()
    log.info("SYSTEM", "Nebula Spark shutdown summary",
             final_status=current.get("status"),
             primary_cloud=current.get("primary_cloud"),
             failover_completed_at=current.get("failover_completed_at"),
             consecutive_failures=current.get("consecutive_failures"))

def _sigint_handler(sig, frame) -> None:
    log.warn("SYSTEM", "Interrupt received. Shutting down.")
    _print_exit_summary()
    sys.exit(0)

def main() -> None:
    log.info("SYSTEM", "Nebula Spark v1.0 initializing",
             primary=config.PRIMARY_HEALTH_URL,
             threshold=config.FAILURE_THRESHOLD,
             interval=config.CHECK_INTERVAL_SECONDS,
             dynatune_alpha=config.DYNATUNE_ALPHA,
             dynatune_beta=config.DYNATUNE_BETA)
             
    signal.signal(signal.SIGINT, _sigint_handler)
    
    loaded = state.get()
    if loaded.get("status") == "failed_over":
        log.warn("SYSTEM", "State file shows previous failover complete. Run state.reset() or delete nebula_state.json to re-arm.")
        return
        
    processor = Processor(
        threshold=config.FAILURE_THRESHOLD,
        alpha=config.DYNATUNE_ALPHA,
        beta=config.DYNATUNE_BETA
    )
    
    log.info("SYSTEM", "Nebula Spark armed. Monitoring primary.")
    
    while True:
        try:
            iteration_start = time.monotonic()
            
            # Step A — Get adaptive timeout from processor
            timeout = processor.get_adaptive_timeout()
            
            # Step B — Run sensor
            sensor_result = sensor.check_health(
                health_url=config.PRIMARY_HEALTH_URL,
                db_url=config.PRIMARY_DB_URL,
                timeout=timeout
            )
            
            # Step C — Log iteration summary
            iteration_ms = (time.monotonic() - iteration_start) * 1000.0
            log.info("OBSERVE", "Iteration complete",
                     status=sensor_result.get("status"),
                     api=sensor_result.get("checks", {}).get("api"),
                     db=sensor_result.get("checks", {}).get("db"),
                     lag=sensor_result.get("replication_lag_seconds"),
                     adaptive_timeout=timeout,
                     consecutive_failures=state.get().get("consecutive_failures"),
                     iteration_ms=iteration_ms)
                     
            # Step D — Process sensor result
            decision = processor.process(sensor_result)
            
            # Step E — Act on decision
            if decision.get("action") == "failover":
                success = actuator.execute_failover(sensor_result)
                if success:
                    log.info("SYSTEM", "Failover sequence completed successfully")
                else:
                    log.error("SYSTEM", "Failover sequence aborted")
                break
                
            # Step F — Check if already failed over
            if state.get().get("status") == "failed_over":
                break
                
            # Step G — Sleep
            time.sleep(config.CHECK_INTERVAL_SECONDS)
            
        except KeyboardInterrupt:
            raise
            
        except Exception as e:
            log.error("SYSTEM", "Unexpected error in main loop",
                      error=str(e), error_type=type(e).__name__)
            time.sleep(config.CHECK_INTERVAL_SECONDS)
            continue
            
    _print_exit_summary()

if __name__ == "__main__":
    main()
