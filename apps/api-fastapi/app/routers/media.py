"""
Media router for Campus Market API.

This module provides endpoints for handling file uploads using MinIO
with pre-signed URLs for efficient direct client-to-storage uploads.
"""

import os
import uuid
from datetime import datetime, timedelta
from typing import Optional

import boto3
from botocore.exceptions import ClientError
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.deps import get_current_user
from app.models import User

router = APIRouter()

# MinIO Configuration
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "campus-market")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

# Initialize MinIO client
s3_client = boto3.client(
    's3',
    endpoint_url=f"http{'s' if MINIO_SECURE else ''}://{MINIO_ENDPOINT}",
    aws_access_key_id=MINIO_ACCESS_KEY,
    aws_secret_access_key=MINIO_SECRET_KEY,
    region_name='us-east-1'  # MinIO doesn't care about region, but boto3 requires it
)


# Request/Response Models
class SignUploadRequest(BaseModel):
    """Request model for signing upload URLs."""
    filename: str
    content_type: str
    file_size: Optional[int] = None


class SignUploadResponse(BaseModel):
    """Response model for signed upload URLs."""
    upload_url: str
    file_key: str
    expires_in: int
    bucket: str


class MediaInfo(BaseModel):
    """Model for media file information."""
    file_key: str
    filename: str
    content_type: str
    file_size: Optional[int] = None
    uploaded_at: datetime
    uploaded_by: str


def generate_file_key(user_id: str, filename: str, content_type: str) -> str:
    """
    Generate a unique file key for storage.
    
    Args:
        user_id: ID of the user uploading the file
        filename: Original filename
        content_type: MIME type of the file
        
    Returns:
        Unique file key for MinIO storage
    """
    # Extract file extension
    file_ext = os.path.splitext(filename)[1].lower()
    
    # Generate unique identifier
    unique_id = str(uuid.uuid4())
    
    # Create organized path structure: user_id/year/month/day/unique_id.ext
    now = datetime.utcnow()
    date_path = f"{now.year}/{now.month:02d}/{now.day:02d}"
    
    return f"uploads/{user_id}/{date_path}/{unique_id}{file_ext}"


def validate_file_type(content_type: str) -> bool:
    """
    Validate if the file type is allowed for upload.
    
    Args:
        content_type: MIME type of the file
        
    Returns:
        True if file type is allowed, False otherwise
    """
    allowed_types = {
        'image/jpeg',
        'image/jpg', 
        'image/png',
        'image/gif',
        'image/webp',
        'image/svg+xml',
        'application/pdf',
        'text/plain',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    }
    
    return content_type.lower() in allowed_types


def validate_file_size(file_size: Optional[int]) -> bool:
    """
    Validate if the file size is within limits.
    
    Args:
        file_size: Size of the file in bytes
        
    Returns:
        True if file size is valid, False otherwise
    """
    if file_size is None:
        return True  # Size validation is optional
    
    # 10MB limit
    max_size = 10 * 1024 * 1024
    return file_size <= max_size


@router.post("/media/sign-upload", response_model=SignUploadResponse)
async def sign_upload_url(
    request: SignUploadRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Generate a pre-signed URL for direct file upload to MinIO.
    
    This endpoint:
    1. Validates the file type and size
    2. Generates a unique file key
    3. Creates a pre-signed URL for PUT operation
    4. Returns the URL and metadata
    
    Args:
        request: Upload request with filename, content_type, and optional file_size
        current_user: Current authenticated user
        
    Returns:
        Pre-signed URL and upload metadata
        
    Raises:
        HTTPException: 400 if file type/size is invalid, 500 if MinIO error
    """
    # Validate file type
    if not validate_file_type(request.content_type):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type '{request.content_type}' is not allowed. Allowed types: images, PDFs, and common documents."
        )
    
    # Validate file size
    if not validate_file_size(request.file_size):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size exceeds the 10MB limit."
        )
    
    # Generate unique file key
    file_key = generate_file_key(
        user_id=str(current_user.id),
        filename=request.filename,
        content_type=request.content_type
    )
    
    try:
        # Generate pre-signed URL for PUT operation
        # URL expires in 1 hour
        expires_in = 3600
        
        upload_url = s3_client.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': MINIO_BUCKET,
                'Key': file_key,
                'ContentType': request.content_type,
            },
            ExpiresIn=expires_in
        )
        
        return SignUploadResponse(
            upload_url=upload_url,
            file_key=file_key,
            expires_in=expires_in,
            bucket=MINIO_BUCKET
        )
        
    except ClientError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate upload URL: {str(e)}"
        )


@router.get("/media/info/{file_key:path}")
async def get_media_info(
    file_key: str,
    current_user: User = Depends(get_current_user)
):
    """
    Get information about a media file.
    
    Args:
        file_key: The file key in MinIO storage
        current_user: Current authenticated user
        
    Returns:
        Media file information
        
    Raises:
        HTTPException: 404 if file not found, 403 if access denied
    """
    try:
        # Check if file exists and get metadata
        response = s3_client.head_object(
            Bucket=MINIO_BUCKET,
            Key=file_key
        )
        
        # Extract metadata
        content_type = response.get('ContentType', 'application/octet-stream')
        file_size = response.get('ContentLength')
        last_modified = response.get('LastModified')
        
        # TODO: Add access control logic here
        # For now, allow access to any file (implement proper access control)
        
        return MediaInfo(
            file_key=file_key,
            filename=os.path.basename(file_key),
            content_type=content_type,
            file_size=file_size,
            uploaded_at=last_modified,
            uploaded_by="unknown"  # TODO: Store and retrieve uploader info
        )
        
    except ClientError as e:
        if e.response['Error']['Code'] == '404':
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to get file info: {str(e)}"
            )


@router.delete("/media/{file_key:path}")
async def delete_media(
    file_key: str,
    current_user: User = Depends(get_current_user)
):
    """
    Delete a media file from MinIO storage.
    
    Args:
        file_key: The file key in MinIO storage
        current_user: Current authenticated user
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 404 if file not found, 403 if access denied, 500 if deletion fails
    """
    try:
        # TODO: Add access control logic here
        # For now, allow deletion of any file (implement proper access control)
        
        # Delete the file
        s3_client.delete_object(
            Bucket=MINIO_BUCKET,
            Key=file_key
        )
        
        return {"message": "File deleted successfully"}
        
    except ClientError as e:
        if e.response['Error']['Code'] == '404':
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found"
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to delete file: {str(e)}"
            )


@router.get("/media/list")
async def list_user_media(
    current_user: User = Depends(get_current_user),
    limit: int = 50,
    prefix: Optional[str] = None
):
    """
    List media files uploaded by the current user.
    
    Args:
        current_user: Current authenticated user
        limit: Maximum number of files to return
        prefix: Optional prefix to filter files
        
    Returns:
        List of user's media files
    """
    try:
        # Default prefix to user's upload directory
        if prefix is None:
            prefix = f"uploads/{current_user.id}/"
        
        # List objects with the given prefix
        response = s3_client.list_objects_v2(
            Bucket=MINIO_BUCKET,
            Prefix=prefix,
            MaxKeys=limit
        )
        
        files = []
        if 'Contents' in response:
            for obj in response['Contents']:
                files.append({
                    "file_key": obj['Key'],
                    "filename": os.path.basename(obj['Key']),
                    "file_size": obj['Size'],
                    "last_modified": obj['LastModified'],
                    "etag": obj['ETag']
                })
        
        return {
            "files": files,
            "count": len(files),
            "prefix": prefix
        }
        
    except ClientError as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list files: {str(e)}"
        )
