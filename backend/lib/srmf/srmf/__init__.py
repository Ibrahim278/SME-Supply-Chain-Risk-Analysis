"""SRMF -- Supplier Risk Management Framework."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("srmf")
except PackageNotFoundError:
    __version__ = "dev"
