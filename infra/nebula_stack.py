from aws_cdk import (
    Stack,
    CfnOutput,
    aws_ec2 as ec2,
)
from constructs import Construct


class NebulaStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        DB_PASSWORD   = self.node.try_get_context("dbPassword")   or "ChangeMe123!"
        REPL_PASSWORD = self.node.try_get_context("replPassword") or "ReplChange456!"
        GCP_IP        = self.node.try_get_context("gcpIp")

        vpc = ec2.Vpc.from_lookup(self, "DefaultVpc", is_default=True)

        sg = ec2.SecurityGroup(self, "NebulaSG",
            vpc=vpc,
            security_group_name="nebula-spark-sg",
            description="Nebula Spark primary node",
            allow_all_outbound=True,
        )

        sg.add_ingress_rule(ec2.Peer.any_ipv4(), ec2.Port.tcp(22),   "SSH")
        sg.add_ingress_rule(ec2.Peer.any_ipv4(), ec2.Port.tcp(8080), "Demo app health")

        if GCP_IP:
            sg.add_ingress_rule(
                ec2.Peer.ipv4(f"{GCP_IP}/32"),
                ec2.Port.tcp(5432),
                "PostgreSQL from GCP VM",
            )
        else:
            sg.add_ingress_rule(
                ec2.Peer.any_ipv4(),
                ec2.Port.tcp(5432),
                "PostgreSQL - TEMP open, lock down with gcpIp later",
            )

        key_pair = ec2.KeyPair(self, "NebulaKeyPair",
            key_pair_name="nebula-spark-key",
        )

        user_data = ec2.UserData.for_linux()
        user_data.add_commands(
            "apt-get update -y",
            "apt-get install -y postgresql postgresql-contrib python3-pip python3-venv git",
            f"sudo -u postgres psql -c \"ALTER SYSTEM SET wal_level = 'replica';\"",
            f"sudo -u postgres psql -c \"ALTER SYSTEM SET max_wal_senders = 3;\"",
            f"sudo -u postgres psql -c \"ALTER SYSTEM SET wal_keep_size = '64MB';\"",
            f"sudo -u postgres psql -c \"ALTER SYSTEM SET listen_addresses = '*';\"",
            f"sudo -u postgres psql -c \"CREATE DATABASE nebuladb;\"",
            f"sudo -u postgres psql -c \"CREATE USER nebula WITH ENCRYPTED PASSWORD '{DB_PASSWORD}';\"",
            f"sudo -u postgres psql -c \"GRANT ALL PRIVILEGES ON DATABASE nebuladb TO nebula;\"",
            f"sudo -u postgres psql -c \"CREATE USER replicator WITH REPLICATION ENCRYPTED PASSWORD '{REPL_PASSWORD}';\"",
            "echo \"host all         nebula      0.0.0.0/0 md5\" >> /etc/postgresql/14/main/pg_hba.conf",
            "echo \"host replication replicator  0.0.0.0/0 md5\" >> /etc/postgresql/14/main/pg_hba.conf",
            "systemctl restart postgresql",
            "systemctl enable postgresql",
            "mkdir -p /home/ubuntu/nebula-app",
            "cd /home/ubuntu/nebula-app && python3 -m venv venv",
            "/home/ubuntu/nebula-app/venv/bin/pip install flask",
            "cat > /home/ubuntu/nebula-app/app.py << 'PYEOF'\n"
            "from flask import Flask, jsonify\n"
            "app = Flask(__name__)\n\n"
            "@app.route('/health')\n"
            "def health():\n"
            "    return jsonify({'status': 'ok', 'source': 'aws-primary'}), 200\n\n"
            "if __name__ == '__main__':\n"
            "    app.run(host='0.0.0.0', port=8080)\n"
            "PYEOF",
            "chown -R ubuntu:ubuntu /home/ubuntu/nebula-app",
            "cat > /etc/systemd/system/nebula-app.service << 'SVCEOF'\n"
            "[Unit]\n"
            "Description=Nebula Spark Demo App\n"
            "After=network.target\n\n"
            "[Service]\n"
            "User=ubuntu\n"
            "WorkingDirectory=/home/ubuntu/nebula-app\n"
            "ExecStart=/home/ubuntu/nebula-app/venv/bin/python app.py\n"
            "Restart=always\n"
            "RestartSec=3\n\n"
            "[Install]\n"
            "WantedBy=multi-user.target\n"
            "SVCEOF",
            "systemctl daemon-reload",
            "systemctl enable nebula-app",
            "systemctl start nebula-app",
        )

        instance = ec2.Instance(self, "NebulaPrimary",
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.T3, ec2.InstanceSize.MICRO
            ),
            machine_image=ec2.MachineImage.lookup(
                name="ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*",
                owners=["099720109477"],
            ),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            security_group=sg,
            key_pair=key_pair,
            user_data=user_data,
            block_devices=[
                ec2.BlockDevice(
                    device_name="/dev/sda1",
                    volume=ec2.BlockDeviceVolume.ebs(
                        20,
                        volume_type=ec2.EbsDeviceVolumeType.GP3,
                    ),
                )
            ],
        )

        CfnOutput(self, "AWS_PUBLIC_IP",   value=instance.instance_public_ip)
        CfnOutput(self, "AWS_INSTANCE_ID", value=instance.instance_id)
        CfnOutput(self, "AWS_REGION",      value=self.region)
        CfnOutput(self, "PRIMARY_DB_URL",
            value=f"postgresql://nebula:{DB_PASSWORD}@{instance.instance_public_ip}:5432/nebuladb"
        )
        CfnOutput(self, "SSH_COMMAND",
            value=f"ssh -i nebula-spark-key.pem ubuntu@{instance.instance_public_ip}"
        )
        CfnOutput(self, "HEALTH_CHECK",
            value=f"curl http://{instance.instance_public_ip}:8080/health"
        )
        CfnOutput(self, "KEY_PAIR_SSM_PATH",
            value=f"aws ssm get-parameter --name /ec2/keypairs/{key_pair.key_pair_id} --with-decryption --query Parameter.Value --output text > nebula-spark-key.pem && chmod 400 nebula-spark-key.pem"
        )