from ..script import apple as script
from ..config import logging
from ..config import path
from ..service import backup as service
import os
import glob
import textwrap
from datetime import datetime

log = logging.get_logger("service-configuration")

MESSAGE_ACCOUNT_NAME = f"""
To save books and notes in Apple Notes, we need two pieces of information: 
the account name and the folder where they're saved.

Let's start with the account name; below you'll find a list of the names you can use. 
For example, if you use iCloud to sync your notes, you'll see "iCloud" below.

Here's what we found:
"""

MESSAGE_FOLDER_NAME = f"""
Now we select the name of the folder where we want to save the note with the information about the books, highlights and notes taken.

Here are the names of the folders present:
"""

def init_configuration():
    account_names_raw = script.apple_script_account_name()
    account_name_selected = set_configuration(account_names_raw, MESSAGE_ACCOUNT_NAME)

    folder_names_raw = script.apple_script_folder_name()
    folder_name_selected = set_configuration(folder_names_raw, MESSAGE_FOLDER_NAME)

    return [account_name_selected, folder_name_selected]

def set_configuration(note_information, message):
    log.info(f'Configuration: {note_information}')
    if isinstance(note_information, str):
        account_names = [s.strip() for s in note_information.split(",") if s.strip()]
    else:
        account_names = [str(s).strip() for s in note_information]

    print(textwrap.dedent(message + note_information))

    lookup = {name.lower(): name for name in account_names}

    while True:
        account_name_selected = input("Please type one of the names listed above: ").strip()
        matched = lookup.get(account_name_selected.lower())

        if matched:
            log.info(f'Selected: {matched.strip()}')
            return matched
        else:
            print(f"'{account_name_selected}' is not in the list. Try again.")

def extract_book_information():
    log.info(f'Search configuration file')
    configuration_list = []
    configuration_file_path = glob.glob(path.CONFIGURATION_FILE_PATH)

    if configuration_file_path and os.path.exists(configuration_file_path[0]):
        log.info(f'Configuration file found, open e load configuration')

        with open(configuration_file_path[0], "r") as file:
            for line in file:
                configuration_list.append(line.strip())
            file.close()

    else:
        log.info(f'Configuration file not found, create it')

        with open(path.CONFIGURATION_FILE_PATH, "w") as file:
            configuration_list = init_configuration()

            for single in configuration_list:
                file.write(f"{single}\n")

            file.close()

    script.apple_script_add_new_note('Apple-Books-' + datetime.today().strftime('%Y-%m-%d'), service.get_book_and_format_for_apple_note(), configuration_list[0], configuration_list[1])