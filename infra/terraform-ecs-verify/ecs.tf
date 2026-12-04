data "aws_caller_identity" "current" {}

resource "aws_ecr_repository" "relay" {
  name         = "${local.name}-relay"
  force_delete = true
}

resource "aws_cloudwatch_log_group" "relay" {
  name              = "/ecs/${local.name}"
  retention_in_days = 1
}

locals {
  ssm_path = "/phone-voice-agent/ecs-verify"
  secret_inputs = {
    ORIGIN_SECRET     = null
    BRIDGE_TOKEN      = var.bridge_token
    BROWSER_KEY       = var.browser_key
    TWILIO_AUTH_TOKEN = var.twilio_auth_token
  }
  secret_names = toset(keys(local.secret_inputs))
}

resource "random_password" "relay" {
  for_each = local.secret_names

  length  = 48
  special = false
}

resource "aws_ssm_parameter" "relay" {
  for_each = local.secret_names

  name  = "${local.ssm_path}/${each.key}"
  type  = "SecureString"
  value = coalesce(local.secret_inputs[each.key], random_password.relay[each.key].result)
}

resource "aws_iam_role" "execution" {
  name                 = "${local.name}-exec"
  permissions_boundary = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/pva-boundary"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "execution" {
  name = "relay-startup"
  role = aws_iam_role.execution.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
        Resource = aws_ecr_repository.relay.arn
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.relay.arn}:log-stream:*"
      },
      {
        Effect   = "Allow"
        Action   = "ssm:GetParameters"
        Resource = "arn:aws:ssm:${local.region}:${data.aws_caller_identity.current.account_id}:parameter${local.ssm_path}/*"
      },
      {
        Effect   = "Allow"
        Action   = "kms:Decrypt"
        Resource = "*"
        Condition = {
          StringEquals = { "kms:ViaService" = "ssm.${local.region}.amazonaws.com" }
        }
      }
    ]
  })
}

resource "aws_ecs_cluster" "verify" {
  name = local.name
}

resource "aws_ecs_task_definition" "relay" {
  family                   = local.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "ARM64"
  }

  container_definitions = jsonencode([{
    name      = "relay"
    image     = coalesce(var.image_uri, "${aws_ecr_repository.relay.repository_url}:latest")
    essential = true
    portMappings = [{
      containerPort = 8080
      protocol      = "tcp"
    }]
    environment = [{
      name  = "RELAY_PUBLIC_URL"
      value = "https://${aws_cloudfront_distribution.relay.domain_name}"
    }]
    secrets = [
      for name, parameter in aws_ssm_parameter.relay : { name = name, valueFrom = parameter.arn }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.relay.name
        awslogs-region        = local.region
        awslogs-stream-prefix = "relay"
      }
    }
  }])
}

resource "aws_ecs_service" "relay" {
  name                               = local.name
  cluster                            = aws_ecs_cluster.verify.id
  task_definition                    = aws_ecs_task_definition.relay.arn
  launch_type                        = "FARGATE"
  desired_count                      = var.desired_count
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  network_configuration {
    subnets          = [aws_subnet.public.id]
    security_groups  = [aws_security_group.task.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.relay.arn
    container_name   = "relay"
    container_port   = 8080
  }

  depends_on = [
    aws_iam_role_policy.execution,
    aws_lb_listener.relay,
    aws_route_table_association.public,
    aws_vpc_security_group_egress_rule.lb_to_task,
    aws_vpc_security_group_ingress_rule.lb_to_task,
    aws_vpc_security_group_egress_rule.task_https,
  ]
}
