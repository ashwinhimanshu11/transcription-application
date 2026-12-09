"""PyInstaller entry point."""
import multiprocessing
multiprocessing.freeze_support()
from app.main import main
main()
