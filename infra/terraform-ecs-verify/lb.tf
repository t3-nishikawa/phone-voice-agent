locals {
  is_nlb      = var.lb_type == "nlb"
  lb_protocol = local.is_nlb ? "TCP" : "HTTP"
}

resource "aws_lb" "relay" {
  name               = "${local.name}-${var.lb_type}"
  internal           = true
  load_balancer_type = local.is_nlb ? "network" : "application"
  security_groups    = [aws_security_group.lb.id]
  subnets            = local.is_nlb ? [aws_subnet.private["apne1-az4"].id] : values(aws_subnet.private)[*].id
  idle_timeout       = local.is_nlb ? null : 300
}

resource "aws_lb_target_group" "relay" {
  name                   = "${local.name}-${var.lb_type}"
  vpc_id                 = aws_vpc.verify.id
  target_type            = "ip"
  protocol               = local.lb_protocol
  port                   = 8080
  deregistration_delay   = 10
  connection_termination = local.is_nlb ? true : null
  preserve_client_ip     = local.is_nlb ? "false" : null

  health_check {
    protocol = "HTTP"
    path     = "/healthz"
    matcher  = "200"
  }
}

resource "aws_lb_listener" "relay" {
  load_balancer_arn = aws_lb.relay.arn
  protocol          = local.lb_protocol
  port              = 80

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.relay.arn
  }
}
