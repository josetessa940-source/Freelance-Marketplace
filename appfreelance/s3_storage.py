import boto3
from django.conf import settings
from botocore.config import Config
import io

def get_s3_client():
    return boto3.client(
        's3',
        endpoint_url=settings.S3_ENDPOINT_URL,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=Config(
            signature_version='s3v4',
            s3={'addressing_style': 'path'}
        )
    )

def upload_file_to_s3(file, object_key):
    s3 = get_s3_client()

    file.open()
    file.seek(0)

    file_data = io.BytesIO(file.read())

    s3.upload_fileobj(
        file_data,
        settings.S3_BUCKET_NAME,
        object_key,
        ExtraArgs={
            'ContentType': file.content_type or 'application/octet-stream'
        }
    )

    s3.head_object(
        Bucket=settings.S3_BUCKET_NAME,
        Key=object_key
    )

    return object_key

def generate_presigned_download_url(object_key):
    s3 = get_s3_client()

    url = s3.generate_presigned_url(
        'get_object',
        Params={
            'Bucket': settings.S3_BUCKET_NAME,
            'Key': object_key},ExpiresIn=3600)

    return url