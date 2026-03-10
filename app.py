import os
import sys
import sqlite3
import logging
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import List, Optional

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from tkcalendar import DateEntry

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


DB_PATH = "patients.db"

logging.basicConfig(
    filename="activity.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


def _resource_path(filename: str) -> str:
    """
    Resolve a resource path both for normal execution and when bundled with PyInstaller.
    """
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))  # type: ignore[attr-defined]
    return os.path.join(base_path, filename)


@dataclass
class Consultation:
    date: str
    symptoms: str
    diagnosis: str
    code: str
    recommendations: str
    days_off: str
    certificate_no: str


@dataclass
class Patient:
    id: Optional[int]
    last_name: str
    first_name: str
    cnp: str
    address: str
    occupation: str
    workplace: str
    notes: str = ""
    consultations: List[Consultation] = field(default_factory=list)


class PatientRepository:
    def __init__(self, db_path: str = DB_PATH) -> None:
        self.conn = sqlite3.connect(db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                last_name TEXT NOT NULL,
                first_name TEXT NOT NULL,
                cnp TEXT,
                address TEXT,
                occupation TEXT,
                workplace TEXT,
                notes TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS consultations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                date TEXT,
                symptoms TEXT,
                diagnosis TEXT,
                code TEXT,
                recommendations TEXT,
                days_off TEXT,
                certificate_no TEXT,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                action TEXT NOT NULL,
                patient_id INTEGER,
                description TEXT,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE SET NULL
            )
            """
        )
        self.conn.commit()

    def log_action(self, action: str, patient_id: Optional[int], description: str) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            INSERT INTO audit_log (timestamp, action, patient_id, description)
            VALUES (?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                action,
                patient_id,
                description,
            ),
        )
        self.conn.commit()

    def list_patients(self) -> List[Patient]:
        cur = self.conn.cursor()
        cur.execute(
            "SELECT id, last_name, first_name, cnp, address, occupation, workplace, notes FROM patients ORDER BY last_name, first_name"
        )
        patients = []
        for row in cur.fetchall():
            patient_id = row[0]
            consultations = self._list_consultations_for_patient(patient_id)
            patients.append(
                Patient(
                    id=patient_id,
                    last_name=row[1],
                    first_name=row[2],
                    cnp=row[3] or "",
                    address=row[4] or "",
                    occupation=row[5] or "",
                    workplace=row[6] or "",
                    notes=row[7] or "",
                    consultations=consultations,
                )
            )
        return patients

    def _list_consultations_for_patient(self, patient_id: int) -> List[Consultation]:
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT date, symptoms, diagnosis, code, recommendations, days_off, certificate_no
            FROM consultations
            WHERE patient_id = ?
            ORDER BY date
            """,
            (patient_id,),
        )
        return [
            Consultation(
                date=row[0] or "",
                symptoms=row[1] or "",
                diagnosis=row[2] or "",
                code=row[3] or "",
                recommendations=row[4] or "",
                days_off=row[5] or "",
                certificate_no=row[6] or "",
            )
            for row in cur.fetchall()
        ]

    def save_patient(self, patient: Patient) -> int:
        cur = self.conn.cursor()
        if patient.id is None:
            cur.execute(
                """
                INSERT INTO patients (last_name, first_name, cnp, address, occupation, workplace, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient.last_name,
                    patient.first_name,
                    patient.cnp,
                    patient.address,
                    patient.occupation,
                    patient.workplace,
                    patient.notes,
                ),
            )
            patient_id = cur.lastrowid
        else:
            cur.execute(
                """
                UPDATE patients
                SET last_name = ?, first_name = ?, cnp = ?, address = ?, occupation = ?, workplace = ?, notes = ?
                WHERE id = ?
                """,
                (
                    patient.last_name,
                    patient.first_name,
                    patient.cnp,
                    patient.address,
                    patient.occupation,
                    patient.workplace,
                    patient.notes,
                    patient.id,
                ),
            )
            patient_id = patient.id

        # Replace consultations for this patient
        cur.execute("DELETE FROM consultations WHERE patient_id = ?", (patient_id,))
        for cons in patient.consultations:
            cur.execute(
                """
                INSERT INTO consultations (patient_id, date, symptoms, diagnosis, code, recommendations, days_off, certificate_no)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    cons.date,
                    cons.symptoms,
                    cons.diagnosis,
                    cons.code,
                    cons.recommendations,
                    cons.days_off,
                    cons.certificate_no,
                ),
            )

        self.conn.commit()
        return patient_id

    def delete_patient(self, patient_id: int) -> None:
        cur = self.conn.cursor()
        cur.execute("DELETE FROM consultations WHERE patient_id = ?", (patient_id,))
        cur.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
        self.conn.commit()


def generate_pdf(patient: Patient, output_path: str) -> None:
    try:
        regular_path = _resource_path("DejaVuSans.ttf")
        bold_path = _resource_path("DejaVuSans-Bold.ttf")
        if not os.path.exists(regular_path) or not os.path.exists(bold_path):
            raise FileNotFoundError("DejaVuSans.ttf or DejaVuSans-Bold.ttf not found")
        pdfmetrics.registerFont(TTFont("DejaVuSans", regular_path))
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", bold_path))
        base_font = "DejaVuSans"
        bold_font = "DejaVuSans-Bold"
    except Exception as e:
        # Explicitly fall back and log so missing fonts are visible during debugging
        logging.warning("Falling back to Helvetica in PDF generation: %s", e)
        base_font = "Helvetica"
        bold_font = "Helvetica-Bold"

    # Draw a fresh page that mimics the official form layout
    c = canvas.Canvas(output_path, pagesize=A4)
    width, height = A4

    margin_x = 18 * mm
    margin_top = height - 18 * mm
    margin_bottom = 18 * mm

    # Outer border similar to preprinted sheet
    c.rect(margin_x, margin_bottom, width - 2 * margin_x, margin_top - margin_bottom)

    # Title
    c.setFont(bold_font, 14)
    c.drawCentredString(
        width / 2, margin_top - 8 * mm, "FIȘA DE CONSULTAȚII MEDICALE - ADULȚI"
    )

    y = margin_top - 18 * mm
    c.setFont(base_font, 9)

    # Patient identity block with visible labels
    c.drawString(margin_x + 4 * mm, y, "Nume:")
    c.drawString(margin_x + 30 * mm, y, f"{patient.last_name}")
    c.drawString(width / 2, y, "Prenume:")
    c.drawString(width / 2 + 20 * mm, y, f"{patient.first_name}")
    y -= 6 * mm
    c.drawString(margin_x + 4 * mm, y, "CNP:")
    c.drawString(margin_x + 25 * mm, y, f"{patient.cnp}")
    y -= 6 * mm
    c.drawString(margin_x + 4 * mm, y, "Domiciliu:")
    c.drawString(margin_x + 30 * mm, y, f"{patient.address}")
    y -= 6 * mm
    c.drawString(margin_x + 4 * mm, y, "Ocupație:")
    c.drawString(margin_x + 30 * mm, y, f"{patient.occupation}")
    c.drawString(width / 2, y, "Loc de muncă:")
    c.drawString(width / 2 + 25 * mm, y, f"{patient.workplace}")
    y -= 8 * mm

    if patient.notes:
        c.drawString(margin_x + 4 * mm, y, "Note:")
        c.drawString(margin_x + 20 * mm, y, f"{patient.notes}")
        y -= 8 * mm

    # Table header for consultations (structure similar to original form)
    table_top = y
    inner_width = width - 2 * margin_x
    # Column widths tuned to fit inside the inner border (sum == inner_width)
    col_widths = [
        18 * mm,  # Data
        35 * mm,  # Simptome
        35 * mm,  # Diagnostic
        16 * mm,  # Cod
        60 * mm,  # Prescripții / Recomandări
        10 * mm,  # Zile concediu
        inner_width - (18 + 35 + 35 + 16 + 60 + 10) * mm,  # Nr. certificat
    ]

    x_positions = [margin_x]
    for w_col in col_widths[:-1]:
        x_positions.append(x_positions[-1] + w_col)

    header_labels = [
        "Data",
        "Simptome",
        "Diagnostic",
        "Cod",
        "Prescripții / Recomandări",
        "Zile conc.",
        "Nr. certificat",
    ]

    c.setFont(bold_font, 8)
    row_height = 8 * mm
    c.rect(margin_x, table_top - row_height, sum(col_widths), row_height)
    for i, label in enumerate(header_labels):
        c.drawString(x_positions[i] + 2 * mm, table_top - row_height + 2 * mm, label)
        if i > 0:
            c.line(x_positions[i], table_top, x_positions[i], table_top - row_height)

    # Table rows with simple multi-line wrapping per cell
    c.setFont(base_font, 8)
    base_row_height = 5 * mm
    y_row = table_top - row_height
    max_rows = 15

    def wrap_text(text: str, max_width: float) -> List[str]:
        """
        Wrap text into multiple lines so that each line fits within max_width.
        """
        clean = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        paragraphs = clean.split("\n")
        lines: List[str] = []
        for para in paragraphs:
            words = para.split()
            if not words:
                lines.append("")
                continue
            current = words[0]
            for w in words[1:]:
                candidate = current + " " + w
                if pdfmetrics.stringWidth(candidate, base_font, 8) <= max_width - 4 * mm:
                    current = candidate
                else:
                    lines.append(current)
                    current = w
            lines.append(current)
        return lines

    for idx, cons in enumerate(patient.consultations[:max_rows]):
        values = [
            cons.date,
            cons.symptoms,
            cons.diagnosis,
            cons.code,
            cons.recommendations,
            cons.days_off,
            cons.certificate_no,
        ]

        wrapped_columns: List[List[str]] = []
        max_lines = 1
        for i, value in enumerate(values):
            col_width = col_widths[i]
            if i in (1, 2, 4):  # multi-line capable columns
                wrapped = wrap_text(value, col_width)
            else:
                wrapped = [value or ""]
            wrapped_columns.append(wrapped)
            if len(wrapped) > max_lines:
                max_lines = len(wrapped)

        row_h = base_row_height * max_lines
        y_row -= row_h
        if y_row < margin_bottom + 10 * mm:
            break  # avoid running off page; simple stop

        # Draw row borders
        c.rect(margin_x, y_row, sum(col_widths), row_h)
        for i in range(1, len(col_widths)):
            c.line(x_positions[i], y_row + row_h, x_positions[i], y_row)

        # Draw cell text
        for i, lines in enumerate(wrapped_columns):
            x_text = x_positions[i] + 2 * mm
            y_text = y_row + row_h - 4 * mm
            for line in lines:
                c.drawString(x_text, y_text, line)
                y_text -= base_row_height

    c.showPage()
    c.save()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Fisa consultatii medicale - adulti")
        self.geometry("1100x600")
        # Ensure the window cannot be shrunk so much that the patients list disappears
        self.minsize(900, 550)

        self.repo = PatientRepository()
        self.current_patient: Optional[Patient] = None
        self.undo_stack: List[Patient] = []

        self._build_ui()
        self._load_patients()

    def _build_ui(self) -> None:
        # Two main columns: patients list on the left, tabs on the right.
        # Give the left column a minimum width so it stays visible on smaller screens.
        self.columnconfigure(0, weight=1, minsize=260)
        self.columnconfigure(1, weight=3)
        self.rowconfigure(0, weight=1)

        # Left side: patient list
        left = ttk.Frame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        ttk.Label(left, text="Pacienți").grid(row=0, column=0, sticky="w")
        self.patient_list = tk.Listbox(left)
        self.patient_list.grid(row=1, column=0, sticky="nsew")
        self.patient_list.bind("<<ListboxSelect>>", self._on_patient_selected)

        btn_frame = ttk.Frame(left)
        btn_frame.grid(row=2, column=0, sticky="ew", pady=5)
        btn_frame.columnconfigure(0, weight=1)

        ttk.Button(btn_frame, text="Pacient nou", command=self._new_patient).grid(
            row=0, column=0, padx=2, pady=1, sticky="ew"
        )
        ttk.Button(btn_frame, text="Salvează pacient", command=self._save_patient).grid(
            row=1, column=0, padx=2, pady=1, sticky="ew"
        )
        ttk.Button(btn_frame, text="Șterge pacient", command=self._delete_patient).grid(
            row=2, column=0, padx=2, pady=1, sticky="ew"
        )
        ttk.Button(btn_frame, text="Generează PDF", command=self._export_pdf).grid(
            row=3, column=0, padx=2, pady=1, sticky="ew"
        )
        ttk.Button(
            btn_frame,
            text="Anulează ultima schimbare",
            command=self._undo_last,
        ).grid(row=4, column=0, padx=2, pady=1, sticky="ew")

        # Right side: patient details and consultations
        right = ttk.Notebook(self)
        right.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)

        self._build_patient_tab(right)
        self._build_consultations_tab(right)

    def _build_patient_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="Date pacient")

        labels = [
            "Nume",
            "Prenume",
            "CNP",
            "Adresă",
            "Ocupație",
            "Loc de muncă",
            "Note",
        ]
        self.patient_entries = {}

        for i, label in enumerate(labels[:-1]):
            ttk.Label(frame, text=label).grid(row=i, column=0, sticky="w", pady=2)
            entry = ttk.Entry(frame, width=50)
            entry.grid(row=i, column=1, sticky="ew", pady=2)
            self.patient_entries[label] = entry

        ttk.Label(frame, text="Note").grid(
            row=len(labels) - 1, column=0, sticky="nw", pady=2
        )
        notes = tk.Text(frame, width=50, height=4)
        notes.grid(row=len(labels) - 1, column=1, sticky="ew", pady=2)
        self.patient_entries["Note"] = notes

        frame.columnconfigure(0, weight=0)
        frame.columnconfigure(1, weight=1)

    def _build_consultations_tab(self, notebook: ttk.Notebook) -> None:
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="Consultații")

        frame.rowconfigure(0, weight=0)
        frame.rowconfigure(1, weight=1)
        frame.rowconfigure(2, weight=0)
        frame.columnconfigure(0, weight=1)

        # Header showing current patient
        self.current_patient_label = ttk.Label(frame, text="Pacient selectat: -")
        self.current_patient_label.grid(row=0, column=0, sticky="w", padx=5, pady=(5, 0))

        top = ttk.Frame(frame)
        top.grid(row=1, column=0, sticky="nsew", pady=5)

        # First row: compact fields
        ttk.Label(top, text="Data").grid(row=0, column=0, padx=2, sticky="w")
        self.cons_date = DateEntry(
            top,
            width=12,
            date_pattern="yyyy-MM-dd",
        )
        self.cons_date.set_date(datetime.now())
        self.cons_date.grid(row=1, column=0, padx=2, sticky="w")

        ttk.Label(top, text="Cod").grid(row=0, column=1, padx=2, sticky="w")
        self.cons_code = ttk.Entry(top, width=8)
        self.cons_code.grid(row=1, column=1, padx=2, sticky="w")

        ttk.Label(top, text="Zile conc.").grid(row=0, column=2, padx=2, sticky="w")
        self.cons_days_off = ttk.Entry(top, width=5)
        self.cons_days_off.grid(row=1, column=2, padx=2, sticky="w")

        ttk.Label(top, text="Nr. certificat").grid(row=0, column=3, padx=2, sticky="w")
        self.cons_cert_no = ttk.Entry(top, width=10)
        self.cons_cert_no.grid(row=1, column=3, padx=2, sticky="w")

        ttk.Button(top, text="Salvează / adaugă consultație", command=self._add_consultation).grid(
            row=1, column=4, padx=4, sticky="e"
        )

        # Second row: horizontally resizable paned window for the large text fields
        paned = ttk.Panedwindow(top, orient="horizontal")
        paned.grid(row=2, column=0, columnspan=5, sticky="nsew", pady=(8, 0))

        simpt_frame = ttk.Frame(paned)
        diag_frame = ttk.Frame(paned)
        prescr_frame = ttk.Frame(paned)

        paned.add(simpt_frame, weight=1)
        paned.add(diag_frame, weight=1)
        paned.add(prescr_frame, weight=1)

        ttk.Label(simpt_frame, text="Simptome").pack(anchor="w")
        self.cons_symptoms = tk.Text(simpt_frame, wrap="word")
        self.cons_symptoms.pack(fill="both", expand=True)

        ttk.Label(diag_frame, text="Diagnostic").pack(anchor="w")
        self.cons_diagnosis = tk.Text(diag_frame, wrap="word")
        self.cons_diagnosis.pack(fill="both", expand=True)

        ttk.Label(prescr_frame, text="Prescripții / Recom.").pack(anchor="w")
        self.cons_recom = tk.Text(prescr_frame, wrap="word")
        self.cons_recom.pack(fill="both", expand=True)

        # Allow the paned window to expand
        top.columnconfigure(0, weight=1)
        top.columnconfigure(1, weight=0)
        top.columnconfigure(2, weight=0)
        top.columnconfigure(3, weight=0)
        top.columnconfigure(4, weight=1)
        top.rowconfigure(2, weight=1)

        columns = (
            "date",
            "symptoms",
            "diagnosis",
            "code",
            "recom",
            "days_off",
            "cert_no",
        )
        self.cons_tree = ttk.Treeview(
            frame, columns=columns, show="headings", height=12
        )
        self.cons_tree.grid(row=2, column=0, sticky="nsew", pady=5)
        self.cons_tree.bind("<<TreeviewSelect>>", self._on_consultation_selected)

        headers = [
            ("date", "Data"),
            ("symptoms", "Simptome"),
            ("diagnosis", "Diagnostic"),
            ("code", "Cod"),
            ("recom", "Prescripții / Recom."),
            ("days_off", "Zile conc."),
            ("cert_no", "Nr. certificat"),
        ]
        for col, text in headers:
            self.cons_tree.heading(col, text=text)
            self.cons_tree.column(col, width=100, anchor="w")

        btn_delete = ttk.Button(
            frame, text="Șterge consultația selectată", command=self._delete_consultation
        )
        btn_delete.grid(row=3, column=0, sticky="e", padx=4, pady=4)

    def _load_patients(self) -> None:
        self.patient_list.delete(0, tk.END)
        self.patients_cache = self.repo.list_patients()
        for p in self.patients_cache:
            self.patient_list.insert(
                tk.END, f"{p.last_name} {p.first_name} (id={p.id})"
            )

    def _collect_patient_from_form(self) -> Patient:
        last_name = self.patient_entries["Nume"].get().strip()
        first_name = self.patient_entries["Prenume"].get().strip()
        if not last_name or not first_name:
            raise ValueError("Numele și prenumele sunt obligatorii.")

        cnp = self.patient_entries["CNP"].get().strip()
        address = self.patient_entries["Adresă"].get().strip()
        occupation = self.patient_entries["Ocupație"].get().strip()
        workplace = self.patient_entries["Loc de muncă"].get().strip()
        notes = self.patient_entries["Note"].get("1.0", "end").strip()

        consultations = []
        for row_id in self.cons_tree.get_children():
            vals = self.cons_tree.item(row_id, "values")
            consultations.append(
                Consultation(
                    date=vals[0],
                    symptoms=vals[1],
                    diagnosis=vals[2],
                    code=vals[3],
                    recommendations=vals[4],
                    days_off=vals[5],
                    certificate_no=vals[6],
                )
            )

        return Patient(
            id=self.current_patient.id if self.current_patient else None,
            last_name=last_name,
            first_name=first_name,
            cnp=cnp,
            address=address,
            occupation=occupation,
            workplace=workplace,
            notes=notes,
            consultations=consultations,
        )

    def _snapshot_current_patient(self) -> Optional[Patient]:
        """
        Take a deep copy of the current patient for undo purposes.
        """
        if not self.current_patient:
            return None
        copied_consults = [
            Consultation(
                date=c.date,
                symptoms=c.symptoms,
                diagnosis=c.diagnosis,
                code=c.code,
                recommendations=c.recommendations,
                days_off=c.days_off,
                certificate_no=c.certificate_no,
            )
            for c in self.current_patient.consultations
        ]
        return Patient(
            id=self.current_patient.id,
            last_name=self.current_patient.last_name,
            first_name=self.current_patient.first_name,
            cnp=self.current_patient.cnp,
            address=self.current_patient.address,
            occupation=self.current_patient.occupation,
            workplace=self.current_patient.workplace,
            notes=self.current_patient.notes,
            consultations=copied_consults,
        )

    def _fill_patient_form(self, patient: Optional[Patient]) -> None:
        entries = self.patient_entries
        for key in ["Nume", "Prenume", "CNP", "Adresă", "Ocupație", "Loc de muncă"]:
            entries[key].delete(0, tk.END)

        entries["Note"].delete("1.0", "end")
        self.cons_tree.delete(*self.cons_tree.get_children())

        if not patient:
            self.current_patient = None
            if hasattr(self, "current_patient_label"):
                self.current_patient_label.config(text="Pacient selectat: -")
            return

        entries["Nume"].insert(0, patient.last_name)
        entries["Prenume"].insert(0, patient.first_name)
        entries["CNP"].insert(0, patient.cnp)
        entries["Adresă"].insert(0, patient.address)
        entries["Ocupație"].insert(0, patient.occupation)
        entries["Loc de muncă"].insert(0, patient.workplace)
        entries["Note"].insert("1.0", patient.notes)

        for cons in patient.consultations:
            self.cons_tree.insert(
                "",
                tk.END,
                values=(
                    cons.date,
                    cons.symptoms,
                    cons.diagnosis,
                    cons.code,
                    cons.recommendations,
                    cons.days_off,
                    cons.certificate_no,
                ),
            )

        self.current_patient = patient
        if hasattr(self, "current_patient_label"):
            self.current_patient_label.config(
                text=f"Pacient selectat: {patient.last_name} {patient.first_name}"
            )

    def _on_patient_selected(self, event) -> None:
        sel = self.patient_list.curselection()
        if not sel:
            return
        idx = sel[0]
        patient = self.patients_cache[idx]
        self._fill_patient_form(patient)

    def _new_patient(self) -> None:
        self.current_patient = None
        self._fill_patient_form(None)

    def _save_patient(self) -> None:
        self._save_patient_internal(show_message=True)

    def _save_patient_internal(self, show_message: bool = False) -> None:
        try:
            # Snapshot before change for undo
            snapshot = self._snapshot_current_patient()
            patient = self._collect_patient_from_form()
        except ValueError as exc:
            messagebox.showerror("Eroare", str(exc))
            return

        patient_id = self.repo.save_patient(patient)
        patient.id = patient_id
        self.current_patient = patient
        self._load_patients()
        if snapshot:
            self.undo_stack.append(snapshot)
        logging.info(
            "Saved patient id=%s nume=%s %s",
            patient.id,
            patient.last_name,
            patient.first_name,
        )
        self.repo.log_action(
            "save_patient",
            patient.id,
            f"Saved patient {patient.last_name} {patient.first_name}",
        )
        if show_message:
            messagebox.showinfo("Salvat", "Pacientul a fost salvat.")

    def _delete_patient(self) -> None:
        if not self.current_patient or self.current_patient.id is None:
            messagebox.showwarning("Atenție", "Nu este selectat niciun pacient.")
            return
        if (
            messagebox.askyesno(
                "Confirmare", "Sigur doriți să ștergeți acest pacient?"
            )
            is False
        ):
            return
        # Snapshot full patient before delete for undo
        snapshot = self._snapshot_current_patient()
        self.repo.delete_patient(self.current_patient.id)
        if snapshot:
            self.undo_stack.append(snapshot)
        logging.info(
            "Deleted patient id=%s nume=%s %s",
            snapshot.id if snapshot else None,
            snapshot.last_name if snapshot else "",
            snapshot.first_name if snapshot else "",
        )
        self.repo.log_action(
            "delete_patient",
            snapshot.id if snapshot else None,  # type: ignore[union-attr]
            f"Deleted patient {snapshot.last_name} {snapshot.first_name}"
            if snapshot
            else "Deleted patient",
        )
        self.current_patient = None
        self._fill_patient_form(None)
        self._load_patients()

    def _add_consultation(self) -> None:
        # DateEntry always has a value; format as ISO date.
        snapshot = self._snapshot_current_patient()
        date = self.cons_date.get_date().strftime("%Y-%m-%d")
        symptoms = self.cons_symptoms.get("1.0", "end").strip()
        diagnosis = self.cons_diagnosis.get("1.0", "end").strip()
        code = self.cons_code.get().strip()
        recom = self.cons_recom.get("1.0", "end").strip()
        days_off = self.cons_days_off.get().strip()
        cert_no = self.cons_cert_no.get().strip()

        selected = self.cons_tree.selection()
        values = (date, symptoms, diagnosis, code, recom, days_off, cert_no)
        if selected:
            # Update existing consultation row
            for item in selected:
                self.cons_tree.item(item, values=values)
        else:
            # Insert new consultation row
            self.cons_tree.insert("", tk.END, values=values)

        # Persist patient (with new / updated consultation) without showing a popup every time.
        # Make sure the undo snapshot reflects state before this action.
        if snapshot:
            self.undo_stack.append(snapshot)
        self._save_patient_internal(show_message=False)
        logging.info("Added/updated consultation for current patient.")
        self.repo.log_action(
            "add_or_update_consultation",
            self.current_patient.id if self.current_patient else None,
            "Added or updated consultation",
        )

        self.cons_date.set_date(datetime.now())
        self.cons_symptoms.delete("1.0", "end")
        self.cons_diagnosis.delete("1.0", "end")
        self.cons_code.delete(0, tk.END)
        self.cons_recom.delete("1.0", "end")
        self.cons_days_off.delete(0, tk.END)
        self.cons_cert_no.delete(0, tk.END)

    def _delete_consultation(self) -> None:
        sel = self.cons_tree.selection()
        if not sel:
            return
        snapshot = self._snapshot_current_patient()
        for item in sel:
            self.cons_tree.delete(item)
        if snapshot:
            self.undo_stack.append(snapshot)
        # Persist after deletion
        self._save_patient_internal(show_message=False)
        logging.info("Deleted consultation for current patient.")
        self.repo.log_action(
            "delete_consultation",
            self.current_patient.id if self.current_patient else None,
            "Deleted consultation",
        )

    def _on_consultation_selected(self, event) -> None:
        sel = self.cons_tree.selection()
        if not sel:
            return
        # Use first selected row to populate edit fields
        item_id = sel[0]
        vals = self.cons_tree.item(item_id, "values")
        if not vals or len(vals) < 7:
            return

        # Populate inputs with the selected consultation
        try:
            self.cons_date.set_date(datetime.strptime(vals[0], "%Y-%m-%d"))
        except Exception:
            # Fallback: keep current date if parsing fails
            pass
        self.cons_symptoms.delete("1.0", "end")
        self.cons_symptoms.insert("1.0", vals[1])
        self.cons_diagnosis.delete("1.0", "end")
        self.cons_diagnosis.insert("1.0", vals[2])
        self.cons_code.delete(0, tk.END)
        self.cons_code.insert(0, vals[3])
        self.cons_recom.delete("1.0", "end")
        self.cons_recom.insert("1.0", vals[4])
        self.cons_days_off.delete(0, tk.END)
        self.cons_days_off.insert(0, vals[5])
        self.cons_cert_no.delete(0, tk.END)
        self.cons_cert_no.insert(0, vals[6])

    def _undo_last(self) -> None:
        if not self.undo_stack:
            messagebox.showinfo("Undo", "Nu există modificări de anulat.")
            return
        patient = self.undo_stack.pop()
        # If patient.id is None, it was a new unsaved patient; just reset form.
        if patient.id is None:
            self._fill_patient_form(None)
            logging.info("Undo to empty patient form.")
            self.repo.log_action("undo", None, "Undo to empty patient form")
            return

        # Restore previous snapshot of this patient
        self.current_patient = patient
        self.repo.save_patient(patient)
        logging.info(
            "Undo applied for patient id=%s nume=%s %s",
            patient.id,
            patient.last_name,
            patient.first_name,
        )
        self.repo.log_action(
            "undo",
            patient.id,
            f"Undo applied for patient {patient.last_name} {patient.first_name}",
        )
        # Reload from DB to refresh lists and UI
        self._load_patients()
        # Re-select this patient in the list and update forms
        for idx, p in enumerate(self.patients_cache):
            if p.id == patient.id:
                self.patient_list.selection_clear(0, tk.END)
                self.patient_list.selection_set(idx)
                self.patient_list.see(idx)
                self._fill_patient_form(p)
                break

    def _export_pdf(self) -> None:
        try:
            patient = self._collect_patient_from_form()
        except ValueError as exc:
            messagebox.showerror("Eroare", str(exc))
            return

        default_name = f"fisa_{patient.last_name}_{patient.first_name}.pdf"
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            initialfile=default_name,
            title="Salvează fișa ca PDF",
        )
        if not path:
            return

        try:
            generate_pdf(patient, path)
        except Exception as exc:
            messagebox.showerror("Eroare la generare PDF", str(exc))
            return

        messagebox.showinfo("Succes", f"PDF generat:\n{path}")


def main() -> None:
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()

