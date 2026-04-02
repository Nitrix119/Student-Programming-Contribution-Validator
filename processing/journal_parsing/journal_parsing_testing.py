import os
import re
from journal_parser import JournalParser
from tika import parser

journal1 = r"E:\HonorsResearchData\personal\CS399 Journal 1.docx"
pdf1 = r"E:\HonorsResearchData\personal\CS399 Journal 1.pdf"

j_parser = JournalParser()
print(j_parser.read_docx(journal1))
print(j_parser.read_pdf(pdf1))