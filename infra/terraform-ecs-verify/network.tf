locals {
  name   = "pva-ecs-verify"
  region = "ap-northeast-1"
}

resource "aws_vpc" "verify" {
  cidr_block           = "10.41.0.0/16"
  enable_dns_hostnames = true
  tags                 = { Name = local.name }
}

resource "aws_internet_gateway" "verify" {
  vpc_id = aws_vpc.verify.id
  tags   = { Name = local.name }
}

resource "aws_subnet" "private" {
  for_each = {
    "apne1-az4" = "10.41.0.0/24" # ap-northeast-1a in the project account
    "apne1-az1" = "10.41.1.0/24" # ap-northeast-1c in the project account
  }

  vpc_id               = aws_vpc.verify.id
  availability_zone_id = each.key
  cidr_block           = each.value
  tags                 = { Name = "${local.name}-private-${each.key}" }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.verify.id
  availability_zone_id    = "apne1-az4"
  cidr_block              = "10.41.2.0/24"
  map_public_ip_on_launch = true
  tags                    = { Name = "${local.name}-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.verify.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.verify.id
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

resource "aws_security_group" "lb" {
  name   = "${local.name}-lb"
  vpc_id = aws_vpc.verify.id
}

resource "aws_security_group" "task" {
  name   = "${local.name}-task"
  vpc_id = aws_vpc.verify.id
}

# CloudFront creates this managed SG in the VPC when the first VPC origin is provisioned.
data "aws_security_group" "cloudfront_vpc_origin" {
  name       = "CloudFront-VPCOrigins-Service-SG"
  vpc_id     = aws_vpc.verify.id
  depends_on = [aws_cloudfront_vpc_origin.relay]
}

resource "aws_vpc_security_group_ingress_rule" "cloudfront_to_lb" {
  security_group_id            = aws_security_group.lb.id
  referenced_security_group_id = data.aws_security_group.cloudfront_vpc_origin.id
  ip_protocol                  = "tcp"
  from_port                    = 80
  to_port                      = 80
}

resource "aws_vpc_security_group_egress_rule" "lb_to_task" {
  security_group_id            = aws_security_group.lb.id
  referenced_security_group_id = aws_security_group.task.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}

resource "aws_vpc_security_group_ingress_rule" "lb_to_task" {
  security_group_id            = aws_security_group.task.id
  referenced_security_group_id = aws_security_group.lb.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}

resource "aws_vpc_security_group_egress_rule" "task_https" {
  security_group_id = aws_security_group.task.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "task_dns_udp" {
  security_group_id = aws_security_group.task.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "udp"
  from_port         = 53
  to_port           = 53
}

resource "aws_vpc_security_group_egress_rule" "task_dns_tcp" {
  security_group_id = aws_security_group.task.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 53
  to_port           = 53
}
