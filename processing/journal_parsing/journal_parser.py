import os
import pandas as pd
import re
from docx import Document
from docx.oxml import CT_P, CT_Tbl
from docx.table import Table
from tika import parser

class JournalParser:
    def __init__(self):
        pass

    @classmethod
    def read_docx(cls, file):
        """Process a DOC file and return all the text inside as a string. Only collects from CT_P and CT_Tbl elements.
        The header of a document is ignored, as including it or not should provide no meaningful data for classification (name and class number).
        Python-Docx is also incapable of reading floating text boxes to my understanding, and trying to do so is not worth the time due to the above reasoning.

        Args:
            file: the path to the file to read

        Returns: the plain text extracted from the file, formatting removed

        """
        doc = Document(file)
        content = ""

        # Processing body content by element as to account for both paragraphs and tables in the order they appear
        # For the uninitiated, CT_P is a python_docx's representation of the XML element <w:p>, for a paragraph.
        # CT_Tbl is the same type of class for <w:tbl>, which is a table.
        for element in doc.element.body:
            if isinstance(element, CT_P):
                content += element.text
                content += " "

            elif isinstance(element, CT_Tbl):
                # Restore python-docx Table object from CT_Tbl for easier parsing of cells
                r = Table(element, doc)
                for row in r.rows:
                    for cell in row.cells:
                        content += cell.text
                        content += " "

        return cls.tweak_formatting(content)

    @classmethod
    def read_pdf(cls, file):
        """Process a PDF file and return all the text inside as a string.
        Apache Tika is used for this, so Java 7+ must be installed.
        Will contain all data from page headers to tables, due to Tika's implementation.

        Args:
            file: the path to the file to read

        Returns: the plain text extracted from the file, formatting removed

        """

        parsed_pdf = parser.from_file(file)
        content = parsed_pdf['content']

        return cls.tweak_formatting(content)

    @classmethod
    def tweak_formatting(cls, content):
        """Returns the input string with adjusted formatting to be tidier for learning, to reduce possible error"""

        # Remove newline characters since PDF reading treats every line overflow as \n
        content = content.replace('\n', ' ')

        # Regex match to replace duplicated whitespaces with just one space
        content = re.sub(r'\s+', ' ', content)

        # Removing leading spaces
        content = content.strip()

        return content

    @classmethod
    def parse(cls, file):
        file_name, file_extension = os.path.splitext(file)
        if file_extension == ".docx":
            return cls.read_docx(file)
        elif file_extension == ".pdf":
            return cls.read_pdf(str(file))
        else:
            raise TypeError("Parser only supports journals in format: .docx, or .pdf")
