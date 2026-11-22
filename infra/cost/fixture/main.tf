terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

# Pricing fixture only. This root module has no deployment workflow.
resource "aws_instance" "representative" {
  ami           = "ami-00000000000000000"
  instance_type = "t3.micro"
  tags = {
    team             = "platform"
    service          = "cost-fixture"
    env              = "test"
    ai_workload_type = "supporting"
  }
}
