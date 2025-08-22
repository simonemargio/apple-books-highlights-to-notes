import sqlite3
import glob
from ..config import path
from ..config import database as db
from ..config import logging

log = logging.get_logger("service-backup")

def get_book_and_format_for_apple_note():
    note_path_file, book_path_file = search_db_files()
    books = connection_to_db_and_execute_query(note_path_file, book_path_file)
    return format_books_info_for_apple_note(books)


def search_db_files():
    log.info('Starting search for the databases needed to obtain the book\'s information')
    note_db_file = glob.glob(path.NOTE_DB_FILE_PATH)
    book_db_file = glob.glob(path.BOOK_DB_FILE_PATH)

    if note_db_file and book_db_file:
        note_db_file_path_complete = note_db_file[0]
        book_db_file_path_complete = book_db_file[0]
        log.info('Database files found!\n' + str(note_db_file) + '\n' + str(book_db_file))
        return note_db_file_path_complete, book_db_file_path_complete
    else:
        log.error('Database files not found!\n' + str(note_db_file) + '\n' + str(book_db_file))
        exit(1)

def connection_to_db_and_execute_query(note_path_file, book_path_file):
    log.info('Database connection')
    connection_note_db = sqlite3.connect(note_path_file)
    cursor_note_db = connection_note_db.cursor()

    cursor_note_db.execute(db.attach_db(book_path_file))
    log.info('Query execution')
    cursor_note_db.execute(db.RETRIVE_DB_BOOK_QUERY)

    rows = cursor_note_db.fetchall()
    books_dict = {}

    for row in rows:
        title, author, rep_text, selected_text, note_text = row

        if title not in books_dict:
            books_dict[title] = {
                'author': author,
                'notes': []
            }

        books_dict[title]['notes'].append({
            'representative_text': rep_text,
            'selected_text': selected_text,
            'note': note_text
        })

    return books_dict

def format_books_info_for_apple_note(books):
    log.info('Starting Formatting for Apple Notes')
    books_info_formatted = ''

    for title, info in books.items():
        books_info_formatted += (f"""
        <br><br>
        <h2>{title}</h2>
        <h4>{info['author']}</h4><br>
        """)

        for note in info['notes']:

            if note['note'] and note['note'].strip():
                books_info_formatted += f"""
                <i>{note['selected_text']}</i><br>
                [{note['note']}]<br><br>
                """
            else:
                books_info_formatted += f"""
                <i>{note['selected_text']}</i><br><br>
                """

    return books_info_formatted