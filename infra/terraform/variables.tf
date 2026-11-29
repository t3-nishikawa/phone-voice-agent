variable "power" {
  description = "on runs the relay and points CloudFront at it; off stops it."
  type        = string

  validation {
    condition     = contains(["on", "off"], var.power)
    error_message = "power must be on or off."
  }
}

data "aws_caller_identity" "current" {}

locals {
  name         = "pva"
  az           = "ap-northeast-1a"
  param_prefix = "/phone-voice-agent/relay" # the one SSM path the relay reads
  bucket       = "pva-artifacts-${data.aws_caller_identity.current.account_id}"

  # Pinned AMI (arm64): al2023-ami-2023.12.20261120.0-kernel-6.18-arm64.
  al2023_ami = "ami-0d3d2b249a03d8c3e"
}
