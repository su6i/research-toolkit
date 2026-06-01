import sqlite3
import os

class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        # Papers table
        c.execute('''CREATE TABLE IF NOT EXISTS papers
                     (id INTEGER PRIMARY KEY, professor TEXT, title TEXT, download_link TEXT, summary_en TEXT, summary_fa TEXT, summary_fr TEXT, interests TEXT)''')
        
        # Migration: Check if new columns exist, if not add them
        c.execute("PRAGMA table_info(papers)")
        columns = [col[1] for col in c.fetchall()]
        if "summary_fa" not in columns:
            c.execute("ALTER TABLE papers ADD COLUMN summary_fa TEXT")
        if "summary_fr" not in columns:
            c.execute("ALTER TABLE papers ADD COLUMN summary_fr TEXT")
                     
        # Professors table
        c.execute('''CREATE TABLE IF NOT EXISTS professors
                     (id INTEGER PRIMARY KEY, name TEXT, interests_summary TEXT, tags TEXT)''')
                     
        conn.commit()
        conn.close()

    def add_paper(self, professor: str, title: str, link: str, summary: str = "", language: str = "English"):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        
        # Check if exists
        c.execute("SELECT id FROM papers WHERE professor = ? AND title = ?", (professor, title))
        row = c.fetchone()
        
        lang_col = "summary_en"
        if language.lower() == "persian": lang_col = "summary_fa"
        elif language.lower() == "french": lang_col = "summary_fr"

        if row:
            # Update existing
            c.execute(f"UPDATE papers SET {lang_col} = ?, download_link = ? WHERE id = ?", (summary, link, row[0]))
        else:
            # Insert new
            c.execute(f"INSERT INTO papers (professor, title, download_link, {lang_col}) VALUES (?, ?, ?, ?)",
                      (professor, title, link, summary))
        
        conn.commit()
        conn.close()

    def get_professor_summary(self):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("""
            SELECT professor, 
                   COUNT(*), 
                   COUNT(summary_en), 
                   COUNT(summary_fa), 
                   COUNT(summary_fr) 
            FROM papers 
            GROUP BY professor
        """)
        summary = c.fetchall()
        conn.close()
        return summary

    def get_papers_by_professor(self, professor_name: str):
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT title, download_link FROM papers WHERE professor = ?", (professor_name,))
        papers = c.fetchall()
        conn.close()
        return papers

    def paper_exists(self, professor: str, title: str) -> bool:
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute("SELECT 1 FROM papers WHERE professor = ? AND title = ?", (professor, title))
        exists = c.fetchone() is not None
        conn.close()
        return exists
