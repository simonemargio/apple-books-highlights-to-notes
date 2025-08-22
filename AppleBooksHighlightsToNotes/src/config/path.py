import pathlib
import os

DIR_PATH = os.getcwd()
NOTE_DB_FILE_PATH = str(pathlib.Path.home() / "Library/Containers/com.apple.iBooksX/Data/Documents/AEAnnotation/*.sqlite")
BOOK_DB_FILE_PATH = str(pathlib.Path.home() / "Library/Containers/com.apple.iBooksX/Data/Documents/BKLibrary/*.sqlite")
LOG_FILE_PATH = str(DIR_PATH + "/app.log")
CONFIGURATION_FILE_PATH = str(DIR_PATH + "/config.conf")