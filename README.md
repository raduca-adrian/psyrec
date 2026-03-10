## Desktop app pentru „Fișa de consultații medicale – ADULȚI”

Aplicatie simplă Python (Tkinter) care:

- **Gestionează pacienți**: salvează mai mulți pacienți într-o bază de date locală SQLite.
- **Reține consultațiile**: puteți adăuga mai multe consultații pentru fiecare pacient.
- **Generează PDF**: creează un raport PDF cu datele pacientului și un tabel de consultații, similar cu fișa de consult medical pentru adulți.

### 1. Instalare dependențe

Asigurați-vă că aveți instalat Python 3.10+ și pip.

În directorul proiectului (`d:\Code\psyrec`):

```bash
pip install -r requirements.txt
```

### 2. Rulare aplicație (din surse)

Din același director:

```bash
python app.py
```

Se va deschide o fereastră desktop cu:

- **Listă de pacienți** în stânga (puteți crea, salva, șterge).
- **Tab „Date pacient”** pentru nume, CNP, adresă, ocupație etc.
- **Tab „Consultații”** unde adăugați rânduri cu data, simptome, diagnostic, cod, recomandări, zile de concediu și nr. certificat.

Apăsați pe **„Generează PDF”** pentru a salva o fișă PDF pentru pacientul curent (datele sunt preluate din formular și din tabelul de consultații).

### 3. Generare executabil Windows (.exe)

Pentru a obține o aplicație Windows „click‑to‑run” (fără să mai rulați comenzi Python), folosim **PyInstaller**.

Din directorul proiectului (`d:\Code\psyrec`), rulați în Command Prompt sau PowerShell:

```bash
build_windows.bat
```

Scriptul va:

- **instala dependențele** (`reportlab` și `pyinstaller`),
- rula PyInstaller cu opțiunile potrivite (`--onefile --windowed`),
- genera un fișier executabil:

```text
dist\psyrec-medical-form.exe
```

Acest `.exe` poate fi copiat pe alte calculatoare Windows (ideal cu același tip de sistem, 64‑bit). La dublu‑click va porni aplicația cu fereastra Tkinter, ca un program normal de Windows.

