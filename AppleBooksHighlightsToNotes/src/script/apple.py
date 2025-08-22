import subprocess

def apple_script_add_new_note(title, body, account, folder):
    return execute_apple_script(f'''
    tell application "Notes"
        tell account "{account}"
            tell folder "{folder}"
                make new note with properties {{name:"{title}", body:"{body}"}}
            end tell
        end tell
    end tell
    ''')

def apple_script_account_name():
    return execute_apple_script(f'''
       tell application "Notes"
	        name of accounts
       end tell
       ''')

def apple_script_folder_name():
    return execute_apple_script(f'''
        tell application "Notes"
            tell account "iCloud"
                name of folders
            end tell
        end tell
       ''')

def execute_apple_script(script):
    return subprocess.run(
        ['osascript', '-e', script],
        capture_output=True,
        text=True
    ).stdout