output "vpc_id" {
  description = "ID of the VPC."
  value       = aws_vpc.main.id
}

output "vpc_cidr_block" {
  description = "CIDR block of the VPC."
  value       = aws_vpc.main.cidr_block
}

output "public_subnet_ids" {
  description = "IDs of the 2 public subnets (ALB placement)."
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "IDs of the 2 private subnets (ECS Fargate tasks and RDS)."
  value       = aws_subnet.private[*].id
}

output "internet_gateway_id" {
  description = "ID of the Internet Gateway."
  value       = aws_internet_gateway.main.id
}

output "nat_gateway_id" {
  description = "ID of the NAT Gateway (single AZ, placed in public_subnet[0])."
  value       = aws_nat_gateway.main.id
}

output "alb_security_group_id" {
  description = "ID of the ALB security group (allows 80/443 inbound from 0.0.0.0/0)."
  value       = aws_security_group.alb.id
}

output "ecs_security_group_id" {
  description = "ID of the ECS security group (allows app_port from alb-sg; all outbound)."
  value       = aws_security_group.ecs.id
}

output "rds_security_group_id" {
  description = "ID of the RDS security group (allows 5432 from ecs-sg only)."
  value       = aws_security_group.rds.id
}

output "sqs_access_security_group_id" {
  description = "ID of the SQS access security group (allows 443 outbound for Worker → SQS)."
  value       = aws_security_group.sqs_access.id
}

output "nat_eip_public_ip" {
  description = "Public IP address of the NAT Gateway's Elastic IP. Use for IP allowlisting on external financial API connections."
  value       = aws_eip.nat.public_ip
}
