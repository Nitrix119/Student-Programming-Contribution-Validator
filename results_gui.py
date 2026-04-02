import tkinter as tk
from tkinter import ttk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd

from legacy.SSH.auto_ssh_manager import AutoSSHManager


class BarGraphFrame(ttk.Frame):
    def __init__(self, parent, labels, values, **kwargs):
        super().__init__(parent, **kwargs)
        self.labels = labels
        self.values = values
        self.figure = Figure(figsize=(5, 3), dpi=100)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self)
        self.canvas.get_tk_widget().pack(fill=tk.X, expand=True)
        self.plot_data()

    def plot_data(self):
        self.ax.clear()
        self.ax.bar(self.labels, self.values, color='teal')
        self.ax.set_title("Journals with N unvalidated claims")
        self.ax.set_ylabel("Number of journals")
        self.ax.set_xticks(self.labels)
        self.ax.set_xticklabels(self.labels, rotation=45, ha='right')
        self.figure.tight_layout()
        self.canvas.draw()

    def update_data(self, new_values):
        self.values = new_values
        self.plot_data()


class LoadingBar(ttk.Frame):
    def __init__(self, parent, width=200, height=20, **kwargs):
        super().__init__(parent, **kwargs)

        self.progress = ttk.Progressbar(self, orient="horizontal",
                                        length=width, mode="determinate")
        self.progress.pack(fill="x", expand=True)
        self.progress["maximum"] = 100  # Treat 100 as full

    def set_progress(self, value):
        # Set progress from a float between 0 and 1
        clamped = max(0, min(1, value))  # Clamp to [0, 1]
        self.progress["value"] = clamped * 100


class ScrollableCardFrame(ttk.Frame):
    def __init__(self, parent, height, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)

        canvas = tk.Canvas(self, borderwidth=0, background="#2e2e2e", height=height)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.scrollable_frame = ttk.Frame(canvas)

        # Create window and store reference
        self.scroll_window = canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")

        # Resize scrollable_frame to match canvas width
        def resize_scrollable_frame(event):
            canvas.itemconfig(self.scroll_window, width=event.width)

        canvas.bind("<Configure>", resize_scrollable_frame)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Mousewheel binding (vertical only)
        self.scrollable_frame.bind("<Enter>", lambda e: self._bind_mousewheel(canvas))
        self.scrollable_frame.bind("<Leave>", lambda e: self._unbind_mousewheel(canvas))

    def add_card(self, card_data):
        card = ttk.Frame(self.scrollable_frame, padding=10, style="Card.TFrame")

        name = ttk.Label(card, text=card_data["name"], style="CardTitle.TLabel")
        title = ttk.Label(card, text=card_data["github_team_name"], style="CardSubtitle.TLabel")
        upi = ttk.Label(card, text=f"UPI: {card_data["upi"]}", style="CardBody.TLabel")
        total_claims = ttk.Label(card, text=f"Total Claims: {card_data["total"]}", style="CardBody.TLabel")
        validated_claims = ttk.Label(card, text=f"Validated: {card_data["validated"]}", style="CardBody.TLabel")
        partially_validated_claims = ttk.Label(card, text=f"Partially Validated: {card_data["partially_validated"]}", style="CardBody.TLabel")
        not_validated_claims = ttk.Label(card, text=f"Not Validated: {card_data["not_validated"]}", style="CardBody.TLabel")
        commits = ttk.Label(card, text=f"Commits Made: {card_data["num_commits"]}", style="CardBody.TLabel")
        skipped_commits = ttk.Label(card, text=f"Notes: ", style="CardBody.TLabel")

        name.pack(anchor="w")
        title.pack(anchor="w", pady=(5, 0))
        upi.pack(anchor="w", pady=(5, 0))
        total_claims.pack(anchor="w", pady=(5, 0))
        validated_claims.pack(anchor="w", pady=(5, 0))
        partially_validated_claims.pack(anchor="w", pady=(5, 0))
        not_validated_claims.pack(anchor="w", pady=(5, 0))
        commits.pack(anchor="w", pady=(5, 0))
        skipped_commits.pack(anchor="w", pady=(5, 0))

        card.pack(fill="x", padx=10, pady=5)

    def _bind_mousewheel(self, canvas):
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 100)), "units"))

    def _unbind_mousewheel(self, canvas):
        canvas.unbind_all("<MouseWheel>")


class ResultsGUI(tk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.pack(fill="both", expand=True)

        # Style definitions
        style = ttk.Style()
        style.configure("Card.TFrame", background="#3a3a3a", relief="raised", borderwidth=2)
        style.configure("CardTitle.TLabel", font=("Helvetica", 14, "bold"), foreground="#f0f0f0", background="#3a3a3a")
        style.configure("CardSubtitle.TLabel", font=("Helvetica", 12, "bold"), foreground="#f0f0f0", background="#3a3a3a")
        style.configure("CardBody.TLabel", font=("Helvetica", 10), foreground="#d0d0d0", background="#3a3a3a")

        # Add bar graph for unvalidated claims
        self.thresholds = [0, 1, 2, 3, 4, 5]
        self.graph_frame = None
        self.create_graph(master)
        # self.after(200, lambda: self.update_graph(pd.Series([n for n in range(len(self.thresholds)+1) for _ in range(n+1)])))

        # Add progress bar
        self.progress_bar = None
        self.progress_label = None
        self.create_progress_bar(master)

        # Add result cards for students
        self.results = pd.DataFrame()
        self.results_cards = None
        self.create_cards(master)

        self.notify("Waiting...", 0, None)

    def run_processing(self, parameters):
        organization, since_date_value, until_date_value, git_roster_path, canvas_roster_path, journal_folder_path = parameters

        print("Running with parameters:")
        print(f"\tOrganization: {organization}")
        print(f"\tSince date: {since_date_value}")
        print(f"\tUnit date: {until_date_value}")
        print(f"\tGit roster: {git_roster_path}")
        print(f"\tCanvas roster: {canvas_roster_path}")
        print(f"\tJournal folder: {journal_folder_path}")

        ssh_manager = AutoSSHManager()
        ssh_manager.uplink.set_org(organization)
        ssh_manager.uplink.send_and_set_roster_file('git', git_roster_path)
        ssh_manager.uplink.send_and_set_roster_file('canvas', canvas_roster_path)
        ssh_manager.uplink.register_observer(self)
        ssh_manager.run_judgement_for_file(journal_folder_path, since_date_value, until_date_value)

    def notify(self, message, progress, data):
        self.update_progress_bar(progress, message)

        if data is not None:
            for _, card_data in data.iterrows():
                self.results_cards.add_card(card_data)
            self.results = data if self.results is None else pd.concat([self.results, data])
            self.update_graph(self.results['not_validated'])


    def create_graph(self, master):
        display_thresholds = [str(x) for x in self.thresholds] + [">5"]
        self.graph_frame = BarGraphFrame(master, display_thresholds, [0] * len(display_thresholds))
        self.graph_frame.pack(fill=tk.BOTH, padx=10, pady=10)

    def update_graph(self, data:pd.Series):
        new_values = [(data == x).sum() for x in self.thresholds]
        new_values.append((data > 5).sum())
        self.graph_frame.update_data(new_values)

    def create_progress_bar(self, master):
        self.progress_bar = LoadingBar(master, width=300)
        self.progress_bar.pack(fill=tk.X, padx=50, pady=0)

        # Create a label, center-aligned under the progress abr
        self.progress_label = tk.Label(master, text="Idle", font=("Consolas", 12))
        self.progress_label.pack(expand=True, anchor="center", pady=10)

    def update_progress_bar(self, progress_value, progress_text):
        self.progress_bar.set_progress(progress_value)
        self.progress_label.config(text=progress_text)

    def create_cards(self, master):
        self.results_cards = ScrollableCardFrame(master, height=1200)
        self.results_cards.pack(fill="x")

if __name__ == "__main__":
    root = tk.Tk()
    root.title("Real-Time Results")
    root.geometry("960x720")
    root.resizable(False, True)
    ResultsGUI(root)
    root.mainloop()
