output "cloudfront_url" {
  value = "https://${aws_cloudfront_distribution.relay.domain_name}"
}

output "ecr_repository_url" {
  value = aws_ecr_repository.relay.repository_url
}
