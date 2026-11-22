"""work-std guard, cloud rules: aws, terraform/tofu, kubectl/helm ask or deny."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "adapters/claude/work-std/scripts/guard.py"


def decision(command: str) -> str:
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "/", "session_id": "t"}
    out = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin"},
        check=True,
    ).stdout
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"


ASK = [
    "aws ec2 describe-instances --profile p --region eu-west-1",
    "aws s3 ls s3://bucket",
    "aws sts get-caller-identity",
    "aws configure list",
    "aws logs filter-log-events --log-group-name g",
    "aws ssm get-parameter --name /x",
    "aws iam list-roles --output json --query 'Roles[].RoleName'",
    "sudo aws ec2 describe-vpcs",
    "aws-vault exec p -- aws ec2 describe-vpcs",
    "terraform plan -lock=false -input=false",
    "terraform -chdir=envs/dev plan -lock=false",
    "tofu plan -lock=false",
    "kubectl get pods -n x",
    "kubectl describe deploy x",
    "kubectl logs pod/x",
    "kubectl get secrets",
    "kubectl config get-contexts",
    "helm list -A",
    "helm get notes x",
    "timeout 30 aws s3 ls",
    "sudo -u ops aws ec2 describe-vpcs",
    "env AWS_PROFILE=p aws ec2 describe-vpcs",
    "echo x | xargs -n1 aws s3 ls",
    "aws configure get region",
    "kubectl --as x get pods",
    "kubectl -v 9 get pods",
    "kubectl rollout status deploy/x",
    "kubectl get pods,cm -o yaml",
    "helm template x ./c --validate",
]

DENY = [
    # aws writes, secrets, data moves, endpoint overrides
    "aws ec2 run-instances --image-id x",
    "aws s3 cp s3://b/k .",
    "aws s3 sync . s3://b",
    "aws s3 rm s3://b/k",
    "aws s3 presign s3://b/k",
    "aws s3api get-object --bucket b --key k out",
    "aws s3api put-object --bucket b --key k",
    "aws secretsmanager get-secret-value --secret-id x",
    "aws secretsmanager batch-get-secret-value --secret-id-list x",
    "aws ssm get-parameter --name /x --with-decryption",
    "aws kms decrypt --ciphertext-blob x",
    "aws sts assume-role --role-arn x --role-session-name y",
    "aws sts get-session-token",
    "aws ecr get-login-password",
    "aws eks get-token --cluster-name x",
    "aws lambda invoke --function-name f out",
    "aws lambda get-function --function-name f",
    "aws logs tail g",
    "aws cloudformation deploy --template-file t",
    "aws configure set region x",
    "aws configure",
    "aws configure export-credentials",
    "aws ec2 describe-instances --endpoint-url https://example.invalid",
    "AWS_ENDPOINT_URL=https://example.invalid aws s3 ls",
    "export AWS_ENDPOINT_URL=https://example.invalid; aws s3 ls",
    "aws ec2 describe-instances --cli-input-json file://x.json",
    "aws configure get aws_secret_access_key",
    "aws configure get aws_session_token --profile p",
    "kubectl get secret x --template '{{.data}}'",
    "kubectl get Secret x -o yaml",
    # qa round: find -exec, comma resources, helm flag order, sensitive output
    "find . -exec aws s3 rm {} \\;",
    "find . -exec terraform apply {} +",
    "find . -name x -exec kubectl delete -f {} \\;",
    "find . -execdir terraform apply \\;",
    "kubectl get pods,secrets -o yaml",
    "kubectl get all,secrets -oyaml",
    "kubectl get secret/x -o json",
    "kubectl get --raw /api/v1/namespaces/x/secrets",
    "helm get -n x values x",
    "helm get --namespace x all x",
    "helm get -o json values x",
    "helm get --revision 2 manifest x",
    "terraform output -show-sensitive",
    "terraform state show -show-sensitive x",
    "kubectl config view --flatten",
    "kubectl config view --minify --flatten",
    # terraform / tofu
    "terraform plan",
    "terraform plan -lock=false -out=tf.plan",
    "terraform plan -lock=false -out tf.plan",
    "TF_CLI_ARGS_plan=-lock=true terraform plan -lock=false",
    "terraform apply",
    "terraform apply -auto-approve",
    "terraform -chdir=envs/dev apply",
    "tofu apply",
    "terraform destroy",
    "terraform import aws_s3_bucket.b b",
    "terraform refresh",
    "terraform taint x",
    "terraform untaint x",
    "terraform state rm x",
    "terraform state mv a b",
    "terraform state push f",
    "terraform state pull",
    "terraform force-unlock 1",
    "terraform workspace new dev",
    "terraform workspace select dev",
    "terraform test",
    "terraform console",
    "terraform login",
    "terraform init -migrate-state",
    "terraform output -json",
    "terraform show -json",
    # kubectl / helm
    "kubectl apply -f x.yaml",
    "kubectl delete pod x",
    "kubectl exec -it x -- sh",
    "kubectl port-forward svc/x 8080",
    "kubectl config use-context x",
    "kubectl config view --raw",
    "kubectl get secret x -o yaml",
    "kubectl get secrets -o jsonpath='{.data}'",
    "helm install x ./c",
    "helm upgrade x ./c",
    "helm uninstall x",
    "helm get values x",
    "helm get all x",
    "helm get manifest x",
    # an ask and a deny in one command: the deny wins
    "aws s3 ls; terraform apply",
    "terraform plan -lock=false && kubectl delete pod x",
    "bash -c 'aws s3 cp s3://b/k .'",
]

ALLOW = [
    "terraform fmt -check -recursive",
    "terraform init -backend=false",
    "terraform validate",
    "tofu validate",
    "terraform providers lock -platform=linux_amd64",
    "terraform version",
    "terraform state list",
    "terraform workspace show",
    "terraform output",
    "aws help",
    "aws ec2 describe-instances help",
    "kubectl kustomize overlays/dev",
    "kubectl explain pod",
    "kubectl version --client",
    "helm template x ./c",
    "helm lint ./c",
    "echo 'terraform apply'",
    "grep -r 'aws s3 cp' .",
    # folders and search terms named like a tool are not commands
    "ls aws/",
    "ls modules/aws",
    "cd terraform && ls",
    "rg terraform .",
    "grep -rn kubectl .",
    "grep -rn aws .",
    "mkdir -p infra/terraform",
    "cat helm/values.yaml",
    "git diff -- terraform",
    "git log --oneline -- aws",
    "find . -name aws",
    "aws --version",
    "terraform",
    "terraform plan -h",
    "terraform apply -help",
]


@pytest.mark.parametrize("command", ASK)
def test_asks_for_reads_that_need_the_users_ok(command):
    assert decision(command) == "ask"


@pytest.mark.parametrize("command", DENY)
def test_denies_writes_secrets_and_overrides(command):
    assert decision(command) == "deny"


@pytest.mark.parametrize("command", ALLOW)
def test_allows_offline_commands(command):
    assert decision(command) == "allow"


def test_fails_closed_without_cloud_rules(tmp_path):
    copy = tmp_path / "guard.py"
    copy.write_text(GUARD.read_text(encoding="utf-8"), encoding="utf-8")  # no cloud.py beside it
    event = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/"}
    result = subprocess.run([sys.executable, "-I", str(copy)], input=json.dumps(event), capture_output=True, text=True)
    assert result.returncode == 2
    assert "work-std:" in result.stderr
