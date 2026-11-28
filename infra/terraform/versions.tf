terraform {
  required_version = "= 1.17.2"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.73.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "= 3.9.1"
    }
  }

  # The state file is committed to git; infra/ops/stack.sh commits and pushes it after every apply.
  backend "local" {}
}

provider "aws" {
  region = "ap-northeast-1"

  default_tags {
    tags = {
      Project = "phone-voice-agent"
    }
  }
}
