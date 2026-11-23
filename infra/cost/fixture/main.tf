terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

# Pricing fixture only. This root module has no deployment workflow.
resource "aws_instance" "representative" {
  ami           = "ami-00000000000000000"
  instance_type = "m5.large"
  tags = {
    team             = "platform"
    service          = "cost-fixture"
    env              = "test"
    ai_workload_type = "supporting"
  }
}
