locals {
  # The relay and voice boxes each read the shared parameters plus their own.
  boxes = toset(["relay", "voice"])
}

data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "box" {
  for_each           = local.boxes
  name               = "${local.name}-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
  # The operator may only create pva-* roles under this boundary (infra/iam/pva-boundary.json).
  permissions_boundary = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:policy/pva-boundary"
}

resource "aws_iam_role_policy_attachment" "ssm_core" {
  for_each   = local.boxes
  role       = aws_iam_role.box[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "box" {
  for_each = local.boxes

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
    actions = ["ssm:GetParametersByPath"]
    resources = [
      for path in ["shared", each.key] :
      "arn:aws:ssm:ap-northeast-1:${data.aws_caller_identity.current.account_id}:parameter${local.param_prefix}/${path}"
    ]
  }
}

resource "aws_iam_role_policy" "box" {
  for_each = local.boxes
  role     = aws_iam_role.box[each.key].id
  policy   = data.aws_iam_policy_document.box[each.key].json
}

resource "aws_iam_instance_profile" "box" {
  for_each = local.boxes
  name     = "${local.name}-${each.key}"
  role     = aws_iam_role.box[each.key].name
}

resource "aws_instance" "nat" {
  ami                    = local.fck_nat_ami
  instance_type          = "t4g.nano"
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.nat.id]
  source_dest_check      = false

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    encrypted   = true
  }

  tags = { Name = "${local.name}-nat" }
}

resource "aws_instance" "relay" {
  ami                    = local.al2023_ami
  instance_type          = "t4g.micro"
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.relay.id]
  iam_instance_profile   = aws_iam_instance_profile.box["relay"].name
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
}

resource "aws_instance" "voice" {
  ami                    = local.al2023_ami
  instance_type          = "t4g.medium"
  subnet_id              = aws_subnet.private.id
  vpc_security_group_ids = [aws_security_group.voice.id]
  iam_instance_profile   = aws_iam_instance_profile.box["voice"].name
  user_data              = file("${path.module}/bootstrap.sh")

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }

  tags = { Name = "${local.name}-voice" }

  # bootstrap.sh installs Docker on first boot, which needs the NAT route.
  depends_on = [aws_route.private_default, aws_route_table_association.private]
}

resource "aws_ec2_instance_state" "box" {
  for_each = {
    nat   = aws_instance.nat.id
    relay = aws_instance.relay.id
    voice = aws_instance.voice.id
  }

  instance_id = each.value
  state       = var.power == "on" ? "running" : "stopped"
}

# Read after the start, so a single apply sees the public DNS name the relay got on this boot.
# While any instance state change is pending, Terraform defers this read to apply time.
data "aws_instance" "relay" {
  count       = var.power == "on" ? 1 : 0
  instance_id = aws_instance.relay.id
  depends_on  = [aws_ec2_instance_state.box]
}
