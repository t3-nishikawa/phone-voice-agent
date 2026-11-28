output "power" {
  value = var.power
}

output "distribution_id" {
  value = aws_cloudfront_distribution.relay.id
}

output "public_url" {
  value = "https://${aws_cloudfront_distribution.relay.domain_name}"
}

output "origin_domain" {
  value = local.origin_domain
}

output "artifact_bucket" {
  value = aws_s3_bucket.artifacts.id
}

output "relay_instance_id" {
  value = aws_instance.relay.id
}

output "voice_instance_id" {
  value = aws_instance.voice.id
}
