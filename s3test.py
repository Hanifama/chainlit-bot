# import boto3
# from botocore.client import Config

# endpoint_url = "https://psbnfafqbmxtbawaxman.supabase.co/storage/v1/s3"
# bucket_name = "kitagapai"

# s3 = boto3.client(
#     "s3",
#     endpoint_url=endpoint_url,
#     aws_access_key_id="330540222bf9e7b28ac3fa0469e5ecf2",
#     aws_secret_access_key="42a62de522ca4a0338665ce5d6a95f61f77ddde9a6ffbd6ae1b1c832a2242d57",
#     config=Config(signature_version="s3v4"),
#     region_name="us-east-1"
# )

# response = s3.list_objects_v2(Bucket=bucket_name)

# print("Isi bucket:")
# for obj in response.get("Contents", []):
#     print("📄", obj["Key"])