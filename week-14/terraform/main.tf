# Demo 4: the same image on Lambda behind a Function URL.
#
#   ../deploy.sh           # creates ECR, builds and pushes, then applies everything
#   terraform output mcp_url
#   ../deploy.sh destroy   # after class
#
# The Function URL is PUBLIC (auth NONE). Fine for a 20-minute demo with no secrets
# behind it; tear it down after class. Real servers use OAuth (see the slides).

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.0"
    }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name" {
  type    = string
  default = "cs1660-mcp"
}

variable "image_tag" {
  type        = string
  description = "Tag pushed by deploy.sh. Changing it is what makes Lambda pick up a new image."
  default     = "v1"
}

# ---------- image registry ----------

resource "aws_ecr_repository" "mcp" {
  name         = var.name
  force_delete = true # so destroy works with images still in it
}

# ---------- state that every instance shares ----------

resource "aws_dynamodb_table" "notes" {
  name         = "${var.name}-notes"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "notebook_id"

  attribute {
    name = "notebook_id"
    type = "S"
  }

  ttl {
    attribute_name = "ttl" # server.py sets 24h
    enabled        = true
  }
}

# ---------- execution role: logs + this one table ----------

resource "aws_iam_role" "lambda" {
  name = "${var.name}-lambda"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "logs" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "notes" {
  name = "notes-table"
  role = aws_iam_role.lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
      Resource = aws_dynamodb_table.notes.arn
    }]
  })
}

# ---------- the function ----------

resource "aws_lambda_function" "mcp" {
  function_name = var.name
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.mcp.repository_url}:${var.image_tag}"
  architectures = ["x86_64"] # deploy.sh builds linux/amd64 to match
  memory_size   = 512
  timeout       = 30

  environment {
    variables = {
      NOTES_TABLE = aws_dynamodb_table.notes.name
    }
  }

  depends_on = [aws_iam_role_policy_attachment.logs]
}

resource "aws_lambda_function_url" "mcp" {
  function_name      = aws_lambda_function.mcp.function_name
  authorization_type = "NONE"
}

# Since Oct 2025 a public Function URL needs BOTH statements.
resource "aws_lambda_permission" "url" {
  statement_id           = "PublicFunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.mcp.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "invoke" {
  statement_id             = "PublicInvokeViaUrlOnly"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.mcp.function_name
  principal                = "*"
  invoked_via_function_url = true
}

output "ecr_url" {
  value = aws_ecr_repository.mcp.repository_url
}

output "mcp_url" {
  value = "${trimsuffix(aws_lambda_function_url.mcp.function_url, "/")}/mcp"
}
