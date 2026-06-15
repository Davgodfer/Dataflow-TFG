import os
import shutil
import uuid
from django.conf import settings
from ..domain.exceptions import UnsupportedFileFormat, StorageError

INGESTION_UPLOAD_SUBDIR = 'ingestion_uploads'
ALLOWED_EXTENSIONS = {'.xlsx', '.xls', '.xlsm', '.csv', '.txt', '.tsv'}


class FileStorageService:
    """
    Saves an uploaded InMemoryUploadedFile to disk under
    MEDIA_ROOT/ingestion_uploads/<uuid12>/<original_name>.

    Responsibilities:
    - Extension whitelist validation
    - Saving to a session-scoped subdirectory
    - Resolving relative paths back to absolute paths
    - Cleaning up uploaded files on demand or by the cleanup command
    """

    def save(self, django_file_object) -> tuple:
        """
        Returns (absolute_path: str, relative_path: str).
        relative_path is stored in ImportJob.stored_file_path.
        """
        original_name = os.path.basename(django_file_object.name)
        ext = os.path.splitext(original_name)[1].lower()

        if ext not in ALLOWED_EXTENSIONS:
            raise UnsupportedFileFormat(
                f"Extension '{ext}' is not supported. "
                f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        session_id = uuid.uuid4().hex[:12]
        upload_root = os.path.join(settings.MEDIA_ROOT, INGESTION_UPLOAD_SUBDIR)
        abs_dir = os.path.join(upload_root, session_id)

        try:
            os.makedirs(abs_dir, exist_ok=True)
            abs_path = os.path.join(abs_dir, original_name)
            with open(abs_path, 'wb+') as dest:
                for chunk in django_file_object.chunks():
                    dest.write(chunk)
        except OSError as exc:
            raise StorageError(f"Could not save file '{original_name}': {exc}") from exc

        rel_path = os.path.relpath(abs_path, settings.MEDIA_ROOT)
        return abs_path, rel_path

    def resolve(self, relative_path: str) -> str:
        """Convert relative_path (from ImportJob) to absolute path."""
        return os.path.join(settings.MEDIA_ROOT, relative_path)

    def cleanup(self, relative_path: str) -> None:
        """Delete the file's session folder (all contents)."""
        abs_path = self.resolve(relative_path)
        parent = os.path.dirname(abs_path)
        if os.path.exists(parent):
            shutil.rmtree(parent, ignore_errors=True)
