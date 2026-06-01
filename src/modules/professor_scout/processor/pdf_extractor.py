import PyPDF2

class PDFExtractor:
    def extract_text(self, filepath: str) -> str:
        """
        Extracts text from a PDF file.
        """
        text = ""
        try:
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    text += page.extract_text() + "\n"
        except Exception as e:
            print(f"Error reading PDF {filepath}: {e}")
            return ""
        return text
