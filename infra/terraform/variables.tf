variable "power" {
  description = "on runs all three instances and points CloudFront at the relay; off stops them."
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
  param_prefix = "/phone-voice-agent"
  bucket       = "pva-artifacts-${data.aws_caller_identity.current.account_id}"

  # Pinned AMIs (arm64). al2023-ami-2023.12.20261120.0-kernel-6.18-arm64 and
  # fck-nat-al2023-hvm-1.4.0-20261109-arm64-ebs (owner 568608671756).
  al2023_ami  = "ami-0d3d2b249a03d8c3e"
  fck_nat_ami = "ami-0acb0c4810802b420"
}
