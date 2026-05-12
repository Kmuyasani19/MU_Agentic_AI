@echo off
echo ========================================
echo Mulungushi University Document Ingestor
echo ========================================
echo.
echo 1. Place your documents in the "raw_docs" folder
echo 2. Supported files: PDF, DOCX, PPTX, TXT
echo.
pause
python admin_add_data.py
echo.
echo Done! Press any key to exit...
pause