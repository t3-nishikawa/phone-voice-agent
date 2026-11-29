data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "relay" {
  name               = "${local.name}-relay"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
  # The operator may only create pva-* roles under this boundary (infra/iam/pva-boundary.json).
  permissions_boundary = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/pva-boundary"
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.relay.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "relay" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.artifacts.arn}/releases/*"]
  }

  statement {
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.ap-northeast-1.amazonaws.com"]
    }
  }

  statement {
    actions   = ["ssm:GetParametersByPath"]
    resources = ["arn:aws:ssm:ap-northeast-1:${data.aws_caller_identity.current.account_id}:parameter${local.param_prefix}"]
  }
}

resource "aws_iam_role_policy" "relay" {
  role   = aws_iam_role.relay.id
  policy = data.aws_iam_policy_document.relay.json
}

resource "aws_iam_instance_profile" "relay" {
  name = "${local.name}-relay"
  role = aws_iam_role.relay.name
}

resource "aws_instance" "relay" {
  ami                    = local.al2023_ami
  instance_type          = "t4g.micro"
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.relay.id]
  iam_instance_profile   = aws_iam_instance_profile.relay.name
  user_data              = file("${path.module}/bootstrap.sh")

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 10
    encrypted   = true
  }

  tags = { Name = "${local.name}-relay" }

  lifecycle {
    # user_data runs only on first boot, and remote-deploy.sh reruns the release's bootstrap.sh on
    # every deploy. The provider applies an edit by stopping and then starting the relay, even on down.
    ignore_changes = [user_data]
  }
}

resource "aws_ec2_instance_state" "relay" {
  instance_id = aws_instance.relay.id
  state       = var.power == "on" ? "running" : "stopped"
}

# Read after the start, so a single apply sees the public DNS name the relay got on this boot.
# While the instance state change is pending, Terraform defers this read to apply time.
data "aws_instance" "relay" {
  count       = var.power == "on" ? 1 : 0
  instance_id = aws_instance.relay.id
  depends_on  = [aws_ec2_instance_state.relay]
}
