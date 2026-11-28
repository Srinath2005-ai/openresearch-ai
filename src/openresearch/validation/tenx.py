"""Streaming validation for 10x Genomics MEX feature-barcode matrices.

The validator checks Matrix Market structure and alignment with feature/barcode
label files. It does not construct a sparse matrix or perform biological analysis.
"""

import csv
import re
from collections.abc import Iterable
from dataclasses import dataclass


_INTEGER_TOKEN = re.compile(r"[0-9]+\Z")
