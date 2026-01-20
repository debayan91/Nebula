terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.117.0"
    }
  }
}

provider "azurerm" {
  features {}
}

resource "azurerm_resource_group" "nebula" {
  name     = "nebula-rg"
  location = "southeastasia"
}

resource "azurerm_virtual_network" "nebula" {
  name                = "nebula-vnet"
  address_space       = ["10.0.0.0/16"]
  location            = azurerm_resource_group.nebula.location
  resource_group_name = azurerm_resource_group.nebula.name
}

resource "azurerm_subnet" "nebula" {
  name                 = "nebula-subnet"
  resource_group_name  = azurerm_resource_group.nebula.name
  virtual_network_name = azurerm_virtual_network.nebula.name
  address_prefixes     = ["10.0.1.0/24"]
}

resource "azurerm_network_security_group" "nebula" {
  name                = "nebula-nsg"
  location            = azurerm_resource_group.nebula.location
  resource_group_name = azurerm_resource_group.nebula.name

  security_rule {
    name                       = "SSH"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "PostgreSQL"
    priority                   = 110
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "5432"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }

  security_rule {
    name                       = "DemoApp"
    priority                   = 120
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "8080"
    source_address_prefix      = "*"
    destination_address_prefix = "*"
  }
}

resource "azurerm_public_ip" "nebula" {
  name                = "nebula-public-ip"
  location            = azurerm_resource_group.nebula.location
  resource_group_name = azurerm_resource_group.nebula.name
  allocation_method   = "Static"
  sku                 = "Standard"
}

resource "azurerm_network_interface" "nebula" {
  name                = "nebula-nic"
  location            = azurerm_resource_group.nebula.location
  resource_group_name = azurerm_resource_group.nebula.name

  depends_on = [azurerm_public_ip.nebula]

  ip_configuration {
    name                          = "internal"
    subnet_id                     = azurerm_subnet.nebula.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.nebula.id
  }
}

resource "azurerm_network_interface_security_group_association" "nebula" {
  network_interface_id      = azurerm_network_interface.nebula.id
  network_security_group_id = azurerm_network_security_group.nebula.id
}

resource "azurerm_linux_virtual_machine" "nebula" {
  name                = "nebula-secondary"
  resource_group_name = azurerm_resource_group.nebula.name
  location            = azurerm_resource_group.nebula.location
  size                = "Standard_B1s"
  admin_username      = "azureuser"

  network_interface_ids = [azurerm_network_interface.nebula.id]

  admin_ssh_key {
    username   = "azureuser"
    public_key = file("./nebula-azure-key.pub")
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS"
    disk_size_gb         = 20
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "0001-com-ubuntu-server-jammy"
    sku       = "22_04-lts"
    version   = "latest"
  }
}

output "AZURE_PUBLIC_IP" {
  value = azurerm_public_ip.nebula.ip_address
}

output "AZURE_VM_NAME" {
  value = azurerm_linux_virtual_machine.nebula.name
}

output "AZURE_RESOURCE_GROUP" {
  value = azurerm_resource_group.nebula.name
}

output "SSH_COMMAND" {
  value = "ssh -i nebula-azure-key azureuser@${azurerm_public_ip.nebula.ip_address}"
}
