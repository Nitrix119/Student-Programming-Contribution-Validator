import threading
import tkinter as tk

from tkcalendar import DateEntry
from tkinter import filedialog

from results_gui import ResultsGUI

class JudgementGUI(tk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.pack(fill="both", expand=True)

        self.git_roster_path = None
        self.canvas_roster_path = None
        self.journal_folder_path = None

        # Main label
        tk.Label(self, text="Program Setup").grid(row=0, column=0, columnspan=3, padx=10, pady=10)

        # Git Roster
        self.git_roster_upload_button = tk.Button(self, text="Upload Git Roster", command=self.upload_git_roster)
        self.git_roster_upload_button.grid(row=1, column=1, pady=4)

        self.git_roster_file_label = tk.Label(self, text="No file selected", wraplength=350)
        self.git_roster_file_label.grid(row=2, column=1, pady=4)

        # Canvas Roster
        self.canvas_roster_upload_button = tk.Button(self, text="Upload Canvas Roster", command=self.upload_canvas_roster)
        self.canvas_roster_upload_button.grid(row=3, column=1, pady=4)

        self.canvas_roster_file_label = tk.Label(self, text="No file selected", wraplength=350)
        self.canvas_roster_file_label.grid(row=4, column=1, pady=4)

        # Journals
        self.journal_folder_upload_button = tk.Button(self, text="Upload Journals (Directory)", command=self.upload_journals)
        self.journal_folder_upload_button.grid(row=5, column=1, pady=4)

        self.journal_folder_file_label = tk.Label(self, text="No file selected", wraplength=350)
        self.journal_folder_file_label.grid(row=6, column=1, pady=4)

        # Date selectors
        tk.Label(self, text="Since Date:").grid(row=7, column=0, padx=10, pady=10)
        self.since_date = DateEntry(self, width=12, background='darkblue',
                               foreground='white', borderwidth=2, date_pattern='y-mm-dd')
        self.since_date.grid(row=8, column=0, padx=10, pady=10)

        tk.Label(self, text="Until Date:").grid(row=7, column=2, padx=10, pady=10)
        self.until_date = DateEntry(self, width=12, background='darkblue',
                               foreground='white', borderwidth=2, date_pattern='y-mm-dd')
        self.until_date.grid(row=8, column=2, padx=10, pady=10)

        # Organization name entry
        tk.Label(self, text="Organization name:").grid(row=9, column=1, padx=10, pady=4)
        self.org_name = tk.Entry(self, width=60)
        self.org_name.grid(row=10, column=0, columnspan=3, padx=10, pady=4)

        tk.Button(self, text="Begin Processing", command=self.execute).grid(row=12, column=0, columnspan=3, pady=20)

    def upload_journals(self):
        self.journal_folder_path = filedialog.askdirectory()
        if self.journal_folder_path:
            self.journal_folder_file_label.config(text=f"- Ready -")

    def upload_git_roster(self):
        self.git_roster_path = filedialog.askopenfilename()
        if self.git_roster_path:
            self.git_roster_file_label.config(text=f"- Ready -")

    def upload_canvas_roster(self):
        self.canvas_roster_path = filedialog.askopenfilename()
        if self.canvas_roster_path:
            self.canvas_roster_file_label.config(text=f"- Ready -")

    def execute(self):
        organization = self.org_name.get()
        since_date_value = self.since_date.get()
        until_date_value = self.until_date.get()

        results_win = tk.Toplevel(self.master)
        results_win.title("Real-Time Results")
        results_win.geometry("960x720")
        results_win.resizable(False, True)
        results_gui = ResultsGUI(results_win)

        parameters = organization, since_date_value, until_date_value, self.git_roster_path, self.canvas_roster_path, self.journal_folder_path
        threading.Thread(target=lambda: results_gui.run_processing(parameters), daemon=True).start()


if __name__ == "__main__":
    # Run the application
    root = tk.Tk()
    root.title("Programming Journal Evaluation Tool")
    JudgementGUI(root)
    root.mainloop()