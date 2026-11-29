# State addresses from before the relay was the only instance. Delete this file after the next
# apply has recorded the moves in terraform.tfstate.
moved {
  from = aws_iam_role.box["relay"]
  to   = aws_iam_role.relay
}

moved {
  from = aws_iam_role_policy_attachment.ssm_core["relay"]
  to   = aws_iam_role_policy_attachment.ssm_core
}

moved {
  from = aws_iam_role_policy.box["relay"]
  to   = aws_iam_role_policy.relay
}

moved {
  from = aws_iam_instance_profile.box["relay"]
  to   = aws_iam_instance_profile.relay
}

moved {
  from = aws_ec2_instance_state.box["relay"]
  to   = aws_ec2_instance_state.relay
}

moved {
  from = aws_vpc_security_group_egress_rule.all["relay"]
  to   = aws_vpc_security_group_egress_rule.relay_egress
}
