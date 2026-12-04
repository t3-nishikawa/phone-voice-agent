variable "lb_type" {
  description = "Internal load balancer to benchmark."
  type        = string
  default     = "nlb"
  nullable    = false

  validation {
    condition     = contains(["nlb", "alb"], var.lb_type)
    error_message = "lb_type must be nlb or alb."
  }
}

variable "desired_count" {
  description = "Start with zero tasks and set to one after pushing the relay image."
  type        = number
  default     = 0
  nullable    = false

  validation {
    condition     = var.desired_count >= 0 && floor(var.desired_count) == var.desired_count
    error_message = "desired_count must be a non-negative integer."
  }
}

variable "image_uri" {
  description = "ARM64 relay image URI. Defaults to :latest in the verification ECR repository."
  type        = string
  default     = null
}

variable "bridge_token" {
  description = "Verification BRIDGE_TOKEN. Generated when omitted."
  type        = string
  default     = null
  sensitive   = true
}

variable "browser_key" {
  description = "Verification BROWSER_KEY. Generated when omitted."
  type        = string
  default     = null
  sensitive   = true
}

variable "twilio_auth_token" {
  description = "Verification TWILIO_AUTH_TOKEN. Generated when omitted."
  type        = string
  default     = null
  sensitive   = true
}
