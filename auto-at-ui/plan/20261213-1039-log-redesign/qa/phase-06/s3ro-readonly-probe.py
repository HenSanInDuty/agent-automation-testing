"""Read-only S3 probe (list / head / get). Run inside temporal-worker via stdin.

No secrets printed.
"""

import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

c = boto3.client(
    "s3",
    endpoint_url=os.environ["RUSTFS_ENDPOINT"],
    aws_access_key_id=os.environ["RUSTFS_ACCESS_KEY"],
    aws_secret_access_key=os.environ["RUSTFS_SECRET_KEY"],
    region_name=os.environ.get("RUSTFS_REGION", "us-east-1"),
    config=Config(s3={"addressing_style": "path"}),
)
B = os.environ["RUSTFS_BUCKET"]
mode = os.environ["MODE"]
if mode == "list":
    prefix = os.environ.get("PREFIX", "")
    tok = None
    while True:
        kw = dict(Bucket=B, Prefix=prefix)
        if tok:
            kw["ContinuationToken"] = tok
        r = c.list_objects_v2(**kw)
        for o in r.get("Contents", []):
            print(o["Key"], o["Size"])
        if not r.get("IsTruncated"):
            break
        tok = r["NextContinuationToken"]
else:
    for key in os.environ["KEYS"].split(","):
        for op in ("head", "get"):
            try:
                if op == "head":
                    r = c.head_object(Bucket=B, Key=key)
                    print(key, "HEAD OK", r["ContentLength"])
                else:
                    r = c.get_object(Bucket=B, Key=key)
                    print(key, "GET OK", len(r["Body"].read()))
            except ClientError as e:
                status = e.response["ResponseMetadata"]["HTTPStatusCode"]
                print(key, op.upper(), "ERR", e.response["Error"].get("Code"), status)
