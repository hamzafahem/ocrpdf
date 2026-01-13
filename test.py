#!/usr/bin/env python
# coding: utf-8

"""
IATA Cargo Invoice Extractor - Desktop Application
Application desktop professionnelle avec interface graphique moderne
"""

import os
import sys
import threading
from pathlib import Path
from datetime import datetime
import warnings
import platform
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from tkinter.font import Font
import queue

# Imports pour PDF et OCR
import fitz
import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageTk
import pandas as pd
import re

warnings.filterwarnings('ignore')

# ============================================================================= 
# CONFIGURATION TESSERACT
# ============================================================================= 

def configure_tesseract():
    """Configure automatiquement Tesseract"""
    possible_paths_windows = [
        r'C:\Program Files\Tesseract-OCR\tesseract.exe',
        r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
        r'C:\Tesseract-OCR\tesseract.exe',
    ]
    
    possible_paths_unix = [
        '/usr/bin/tesseract',
        '/usr/local/bin/tesseract',
        '/opt/homebrew/bin/tesseract'
    ]
    
    system = platform.system()
    paths_to_check = possible_paths_windows if system == 'Windows' else possible_paths_unix
    
    try:
        pytesseract.get_tesseract_version()
        return True
    except:
        pass
    
    for path in paths_to_check:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            try:
                pytesseract.get_tesseract_version()
                return True
            except:
                continue
    
    return False

# ============================================================================= 
# CLASSES DE TRAITEMENT (Identiques à ton script original)
# ============================================================================= 

class PDFToImageConverter:
    """Convertit les PDFs en images"""
    
    def __init__(self, pdf_folder: str, output_folder: str = None, dpi: int = 200):
        self.pdf_folder = Path(pdf_folder)
        self.output_folder = Path(output_folder) if output_folder else self.pdf_folder / "images_extraites"
        self.dpi = dpi
        self.zoom = dpi / 72
        
    def convert_pages(self, pdf_path: Path, pages: list) -> int:
        """Convertit les pages spécifiées d'un PDF"""
        total_images = 0
        pdf_name = pdf_path.stem
        
        try:
            doc = fitz.open(pdf_path)
            
            for page_num in pages:
                try:
                    page = doc[page_num - 1]
                    mat = fitz.Matrix(self.zoom, self.zoom)
                    pix = page.get_pixmap(matrix=mat)
                    
                    image_name = f"{pdf_name}_page{page_num}.png"
                    image_path = self.output_folder / image_name
                    
                    pix.save(image_path)
                    total_images += 1
                    
                except Exception as e:
                    print(f"Erreur page {page_num}: {e}")
            
            doc.close()
            
        except Exception as e:
            print(f"Erreur PDF: {e}")
        
        return total_images

class IATAExtractorComplete:
    """Extracteur IATA complet"""
    
    def __init__(self, image_path: str):
        self.image_path = image_path
        self.pdf_origin = Path(image_path).stem
    
    def enhance_image(self):
        image = cv2.imread(self.image_path)
        if image is None:
            raise ValueError(f"Impossible de charger: {self.image_path}")
        
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        scale = 4.0
        width = int(gray.shape[1] * scale)
        height = int(gray.shape[0] * scale)
        upscaled = cv2.resize(gray, (width, height), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=15, templateWindowSize=7, searchWindowSize=25)
        clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(16, 16))
        enhanced = clahe.apply(denoised)
        normalized = cv2.normalize(enhanced, None, 0, 255, cv2.NORM_MINMAX)
        _, binary = cv2.threshold(normalized, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_header_region(self):
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height = gray.shape[0]
        header = gray[0:int(height * 0.25), :]
        scale = 5.0
        width = int(header.shape[1] * scale)
        h = int(header.shape[0] * scale)
        upscaled = cv2.resize(header, (width, h), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=20, templateWindowSize=7, searchWindowSize=31)
        clahe = cv2.createCLAHE(clipLimit=5.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_top_right_region(self):
        image = cv2.imread(self.image_path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape
        top_right = gray[0:int(height * 0.25), int(width * 0.40):]
        scale = 6.0
        w = int(top_right.shape[1] * scale)
        h = int(top_right.shape[0] * scale)
        upscaled = cv2.resize(top_right, (w, h), interpolation=cv2.INTER_CUBIC)
        denoised = cv2.fastNlMeansDenoising(upscaled, None, h=25, templateWindowSize=7, searchWindowSize=31)
        clahe = cv2.createCLAHE(clipLimit=6.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        return binary
    
    def extract_invoice_info(self, top_right_image):
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(top_right_image)
        text = pytesseract.image_to_string(pil_image, config=config, lang='eng')
        
        config2 = '--oem 3 --psm 11'
        text2 = pytesseract.image_to_string(pil_image, config=config2, lang='eng')
        combined_text = text + "\n" + text2
        
        invoice_nr = "N/A"
        invoice_date = "N/A"
        
        patterns_nr = [
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'INVOICE\s+NR\s*[:\-]?\s*([A-Z]{2}\d{3}\d{6})',
            r'NR\s*[:\-]?\s*([A-Z]{2}-\d{3}-\d{6})',
            r'\b([A-Z]{2}-\d{3}-\d{6})\b',
        ]
        
        for pattern in patterns_nr:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                invoice_nr = match.group(1).strip()
                if '-' not in invoice_nr and len(invoice_nr) == 11:
                    invoice_nr = f"{invoice_nr[:2]}-{invoice_nr[2:5]}-{invoice_nr[5:]}"
                break
        
        patterns_date = [
            r'INVOICE\s+DATE\s*[:\-]?\s*(\d{2}[-/]\s*[A-Z]{3}[-/]\s*\d{2})',
            r'DATE\s*[:\-]?\s*(\d{2}[-/]\s*[A-Z]{3}[-/]\s*\d{2})',
            r'\b(\d{2}[-/\s]*[A-Z]{3}[-/\s]*\d{2})\b',
        ]
        
        for pattern in patterns_date:
            match = re.search(pattern, combined_text, re.IGNORECASE)
            if match:
                date_str = re.sub(r'[/\s]+', '-', match.group(1).strip())
                invoice_date = date_str
                break
        
        return invoice_nr, invoice_date
    
    def _extract_airline(self, text):
        pattern1 = r'AIRLINE\s*:\s*(\d{2,3})'
        match = re.search(pattern1, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        pattern2 = r'AIRLINE[^\d]*(\d{2,3})'
        match = re.search(pattern2, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        return "N/A"
    
    def _extract_fournisseur(self, text):
        text = text.replace('Roval', 'Royal').replace('Rir', 'Air')
        
        airlines_db = [
            'Royal Air Maroc', 'Air France', 'Emirates', 'Turkish Airlines',
            'Lufthansa', 'Qatar Airways', 'Etihad', 'Air Arabia', 'RAM'
        ]
        
        for airline in airlines_db:
            pattern = re.escape(airline).replace(r'\ ', r'\s+')
            if re.search(pattern, text, re.IGNORECASE):
                return airline
        
        return "N/A"
    
    def extract_data_lines(self, image):
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(image)
        data = pytesseract.image_to_data(pil_image, config=config, lang='eng', output_type=pytesseract.Output.DICT)
        
        data_start_y = int(image.shape[0] * 0.20)
        lines_dict = {}
        tolerance_y = 20
        
        for i, text in enumerate(data['text']):
            if data['conf'][i] > 0 and text.strip():
                y = data['top'][i]
                if y < data_start_y:
                    continue
                
                x = data['left'][i]
                line_y = None
                
                for existing_y in lines_dict.keys():
                    if abs(y - existing_y) < tolerance_y:
                        line_y = existing_y
                        break
                
                if line_y is None:
                    line_y = y
                    lines_dict[line_y] = []
                
                lines_dict[line_y].append({'text': text.strip(), 'x': x, 'y': y, 'conf': data['conf'][i]})
        
        for y in lines_dict:
            lines_dict[y] = sorted(lines_dict[y], key=lambda item: item['x'])
        
        return lines_dict
    
    def parse_data_line_sequential(self, line_items: list) -> dict:
        if not line_items or len(line_items) < 5:
            return None
        
        full_line = ' '.join([item['text'] for item in line_items])
        
        skip_patterns = [
            r'^\s*IATA', r'^\s*AGENT', r'^\s*AWB\s+SP', r'^\s*SERIAL',
            r'^\s*TOTAL', r'^\s*GRAND', r'^\s*INVOICE', r'^\s*VAT'
        ]
        
        for pattern in skip_patterns:
            if re.search(pattern, full_line, re.IGNORECASE):
                return None
        
        awb = None
        for item in line_items[:5]:
            if re.match(r'^\d{8}$', item['text']):
                awb = item['text']
                break
        
        if not awb:
            return None
        
        sp_orgdes = None
        for item in line_items[:8]:
            if re.match(r'^[A-Z]{5,9}$', item['text'].upper()):
                sp_orgdes = item['text'].upper()
                break
        
        if not sp_orgdes:
            return None
        
        all_numbers = []
        for item in line_items:
            text = item['text']
            if re.match(r'^-?\d+\.?\d*$', text) and text != awb:
                all_numbers.append(text)
        
        if len(all_numbers) < 11:
            return None
        
        all_numbers = all_numbers[:11]
        
        return {
            'AWB_SERIAL': awb,
            'SP_ORGDES': sp_orgdes,
            'WEIGHT': all_numbers[0],
            'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES': all_numbers[1],
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL': all_numbers[2],
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES': all_numbers[3],
            'COLLECT_CHARGES_OTHER_DUE_AGENT': all_numbers[4],
            'COMMISSION': all_numbers[5],
            'INCENTIVE': all_numbers[6],
            'NET_AMOUNT_BEFORE_TAX': all_numbers[7],
            'Tax': all_numbers[8],
            'NET_AMOUNT_PAYABLE': all_numbers[9],
            'EXEC_DATE_AWB': all_numbers[10]
        }
    
    def clean_number(self, value: str) -> float:
        if not value or not str(value).strip():
            return 0.0
        
        cleaned = re.sub(r'[^0-9.\-]', '', str(value)).strip()
        
        if not cleaned or cleaned in ['.', '-', '.-', '-.']:
            return 0.0
        
        try:
            val = float(cleaned)
            return round(val, 2) if abs(val) < 1e8 else 0.0
        except:
            return 0.0
    
    def extract(self) -> pd.DataFrame:
        """Extraction complète"""
        enhanced = self.enhance_image()
        header_image = self.extract_header_region()
        
        config = '--oem 3 --psm 6'
        pil_image = Image.fromarray(enhanced)
        text = pytesseract.image_to_string(pil_image, config=config, lang='eng')
        
        top_right_image = self.extract_top_right_region()
        invoice_nr, invoice_date = self.extract_invoice_info(top_right_image)
        
        config_header = '--oem 3 --psm 6'
        pil_header = Image.fromarray(header_image)
        header_text = pytesseract.image_to_string(pil_header, config=config_header, lang='eng')
        
        combined_text = header_text + "\n" + text
        airline = self._extract_airline(combined_text)
        fournisseur = self._extract_fournisseur(combined_text)
        
        lines_dict = self.extract_data_lines(enhanced)
        data_rows = []
        
        for y in sorted(lines_dict.keys()):
            line_items = lines_dict[y]
            parsed = self.parse_data_line_sequential(line_items)
            
            if parsed:
                parsed.update({
                    'PDF': self.pdf_origin,
                    'AIRLINE': airline,
                    'FOURNISSEUR': fournisseur,
                    'INVOICE_NR': invoice_nr,
                    'INVOICE_DATE': invoice_date
                })
                data_rows.append(parsed)
        
        if not data_rows:
            return pd.DataFrame()
        
        df = pd.DataFrame(data_rows)
        
        cols_order = [
            'PDF', 'AIRLINE', 'FOURNISSEUR', 'INVOICE_NR', 'INVOICE_DATE',
            'AWB_SERIAL', 'SP_ORGDES', 'WEIGHT',
            'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES',
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL',
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES',
            'COLLECT_CHARGES_OTHER_DUE_AGENT',
            'COMMISSION', 'INCENTIVE', 'NET_AMOUNT_BEFORE_TAX',
            'Tax', 'NET_AMOUNT_PAYABLE', 'EXEC_DATE_AWB'
        ]
        
        cols_present = [col for col in cols_order if col in df.columns]
        df = df[cols_present]
        
        df['AWB_SERIAL'] = df['AWB_SERIAL'].apply(lambda x: re.sub(r'\D', '', str(x)))
        df = df[df['AWB_SERIAL'].str.len() == 8]
        
        numeric_cols = [
            'WEIGHT', 'PREPAID_CHARGES_WEIGHT_VALUATION_CHARGES',
            'PREPAID_CHARGES_OTHER_CHARGES_DUE_AIRL',
            'COLLECT_CHARGES_WEIGHT_VALUATION_CHARGES',
            'COLLECT_CHARGES_OTHER_DUE_AGENT',
            'COMMISSION', 'INCENTIVE', 'NET_AMOUNT_BEFORE_TAX',
            'Tax', 'NET_AMOUNT_PAYABLE'
        ]
        
        for col in numeric_cols:
            if col in df.columns:
                df[col] = df[col].apply(self.clean_number)
        
        df.insert(1, 'N° Docket', df['AIRLINE'] + '-' + df['AWB_SERIAL'])
        
        return df

def transform_to_accounting_format(df_iata: pd.DataFrame) -> pd.DataFrame:
    """Transforme en format comptabilité"""
    return pd.DataFrame({
        'Company code': df_iata['AIRLINE'],
        'LTA': df_iata['N° Docket'],
        'Product': '',
        'INVOICE NB': df_iata['INVOICE_NR'],
        'INVOICE DATE': df_iata['INVOICE_DATE'],
        'SUPLIER': df_iata['FOURNISSEUR'],
        'Quantity': 1,
        'PRICE HT': df_iata['NET_AMOUNT_BEFORE_TAX'],
        'TVA': 0,
        'PRICE TTC': df_iata['NET_AMOUNT_BEFORE_TAX']
    })

# ============================================================================= 
# APPLICATION GUI MODERNE
# ============================================================================= 

class IATAExtractorApp:
    """Application Desktop IATA Extractor avec interface moderne"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("IATA Cargo Invoice Extractor")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)
        
        # Couleurs du thème MedAfrica (orange et professionnel)
        self.colors = {
            'primary': '#FF6B35',      # Orange vif
            'primary_dark': '#E55A2B',  # Orange foncé
            'secondary': '#004E89',     # Bleu foncé
            'bg': '#F8F9FA',           # Gris très clair
            'bg_dark': '#E9ECEF',      # Gris clair
            'text': '#212529',         # Noir
            'text_light': '#6C757D',   # Gris
            'success': '#28A745',      # Vert
            'white': '#FFFFFF'
        }
        
        # Variables
        self.pdf_folder = tk.StringVar()
        self.output_folder = tk.StringVar()
        self.dpi_var = tk.IntVar(value=200)
        self.selected_pdfs = {}
        self.processing = False
        self.log_queue = queue.Queue()
        
        # Configuration du style
        self.setup_styles()
        
        # Construction de l'interface
        self.build_ui()
        
        # Vérification de Tesseract
        self.check_tesseract()
        
        # Timer pour mettre à jour les logs
        self.update_logs()
    
    def setup_styles(self):
        """Configure les styles ttk"""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Style pour les boutons principaux
        style.configure('Primary.TButton',
                       background=self.colors['primary'],
                       foreground='white',
                       borderwidth=0,
                       focuscolor='none',
                       padding=10,
                       font=('Segoe UI', 10, 'bold'))
        
        style.map('Primary.TButton',
                 background=[('active', self.colors['primary_dark'])])
        
        # Style pour les boutons secondaires
        style.configure('Secondary.TButton',
                       background=self.colors['secondary'],
                       foreground='white',
                       borderwidth=0,
                       padding=8,
                       font=('Segoe UI', 9))
        
        # Style pour les labels
        style.configure('Title.TLabel',
                       font=('Segoe UI', 24, 'bold'),
                       foreground=self.colors['secondary'])
        
        style.configure('Subtitle.TLabel',
                       font=('Segoe UI', 12),
                       foreground=self.colors['text_light'])
        
        style.configure('Header.TLabel',
                       font=('Segoe UI', 14, 'bold'),
                       foreground=self.colors['text'])
    
    def build_ui(self):
        """Construit l'interface utilisateur"""
        # Frame principal
        main_frame = tk.Frame(self.root, bg=self.colors['bg'])
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # En-tête
        self.build_header(main_frame)
        
        # Zone de contenu avec scroll
        canvas = tk.Canvas(main_frame, bg=self.colors['bg'], highlightthickness=0)
        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg=self.colors['bg'])
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # Configuration
        self.build_configuration_section(scrollable_frame)
        
        # Sélection des PDFs
        self.build_pdf_selection_section(scrollable_frame)
        
        # Contrôles
        self.build_controls_section(scrollable_frame)
        
        # Logs
        self.build_logs_section(scrollable_frame)
        
        canvas.pack(side="left", fill="both", expand=True, padx=20, pady=20)
        scrollbar.pack(side="right", fill="y")
    
    def build_header(self, parent):
        """Construit l'en-tête"""
        header = tk.Frame(parent, bg=self.colors['primary'], height=120)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        
        title_frame = tk.Frame(header, bg=self.colors['primary'])
        title_frame.pack(expand=True)
        
        title = tk.Label(title_frame, 
                        text="✈️ IATA Cargo Invoice Extractor",
                        font=('Segoe UI', 28, 'bold'),
                        bg=self.colors['primary'],
                        fg='white')
        title.pack(pady=5)
        
        subtitle = tk.Label(title_frame,
                           text="Extraction automatique de données depuis vos factures cargo",
                           font=('Segoe UI', 12),
                           bg=self.colors['primary'],
                           fg='white')
        subtitle.pack()
    
    def build_configuration_section(self, parent):
        """Section de configuration"""
        section = self.create_section(parent, "⚙️ Configuration")
        
        # Dossier PDF
        pdf_frame = tk.Frame(section, bg='white')
        pdf_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(pdf_frame, text="Dossier des PDFs:", 
                font=('Segoe UI', 10, 'bold'),
                bg='white').pack(side=tk.LEFT, padx=5)
        
        tk.Entry(pdf_frame, textvariable=self.pdf_folder, 
                font=('Segoe UI', 10),
                width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        
        tk.Button(pdf_frame, text="📁 Parcourir",
                 command=self.browse_pdf_folder,
                 bg=self.colors['secondary'],
                 fg='white',
                 font=('Segoe UI', 9),
                 cursor='hand2',
                 relief=tk.FLAT,
                 padx=15,
                 pady=5).pack(side=tk.LEFT, padx=5)
        
        # Dossier de sortie
        output_frame = tk.Frame(section, bg='white')
        output_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(output_frame, text="Dossier de sortie:", 
                font=('Segoe UI', 10, 'bold'),
                bg='white').pack(side=tk.LEFT, padx=5)
        
        tk.Entry(output_frame, textvariable=self.output_folder,
                font=('Segoe UI', 10),
                width=50).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)
        
        tk.Button(output_frame, text="📁 Parcourir",
                 command=self.browse_output_folder,
                 bg=self.colors['secondary'],
                 fg='white',
                 font=('Segoe UI', 9),
                 cursor='hand2',
                 relief=tk.FLAT,
                 padx=15,
                 pady=5).pack(side=tk.LEFT, padx=5)
        
        # DPI
        dpi_frame = tk.Frame(section, bg='white')
        dpi_frame.pack(fill=tk.X, pady=5)
        
        tk.Label(dpi_frame, text="Résolution DPI:", 
                font=('Segoe UI', 10, 'bold'),
                bg='white').pack(side=tk.LEFT, padx=5)
        
        tk.Spinbox(dpi_frame, from_=100, to=300, 
                  textvariable=self.dpi_var,
                  font=('Segoe UI', 10),
                  width=10).pack(side=tk.LEFT, padx=5)
        
        tk.Label(dpi_frame, text="(200 recommandé)", 
                font=('Segoe UI', 9),
                fg=self.colors['text_light'],
                bg='white').pack(side=tk.LEFT, padx=5)
    
    def build_pdf_selection_section(self, parent):
        """Section de sélection des PDFs"""
        self.pdf_section = self.create_section(parent, "📄 Sélection des Pages")
        
        self.pdf_list_frame = tk.Frame(self.pdf_section, bg='white')
        self.pdf_list_frame.pack(fill=tk.BOTH, expand=True)
        
        info = tk.Label(self.pdf_list_frame,
                       text="Chargez d'abord un dossier PDF pour voir les fichiers disponibles",
                       font=('Segoe UI', 10),
                       fg=self.colors['text_light'],
                       bg='white')
        info.pack(pady=20)
    
    def build_controls_section(self, parent):
        """Section des contrôles"""
        section = tk.Frame(parent, bg=self.colors['bg'])
        section.pack(fill=tk.X, pady=20)
        
        controls = tk.Frame(section, bg=self.colors['bg'])
        controls.pack()
        
        self.start_btn = tk.Button(controls,
                                   text="▶️ Démarrer l'extraction",
                                   command=self.start_extraction,
                                   bg=self.colors['primary'],
                                   fg='white',
                                   font=('Segoe UI', 12, 'bold'),
                                   cursor='hand2',
                                   relief=tk.FLAT,
                                   padx=30,
                                   pady=15)
        self.start_btn.pack(side=tk.LEFT, padx=10)
        
        self.stop_btn = tk.Button(controls,
                                  text="⏹️ Arrêter",
                                  command=self.stop_extraction,
                                  bg=self.colors['text_light'],
                                  fg='white',
                                  font=('Segoe UI', 10),
                                  cursor='hand2',
                                  relief=tk.FLAT,
                                  padx=20,
                                  pady=12,
                                  state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=10)
        
        self.progress = ttk.Progressbar(section, mode='indeterminate')
        self.progress.pack(fill=tk.X, pady=10)
    
    def build_logs_section(self, parent):
        """Section des logs"""
        section = self.create_section(parent, "📋 Logs d'extraction")
        
        self.log_text = scrolledtext.ScrolledText(section,
                                                  height=15,
                                                  font=('Consolas', 9),
                                                  bg='#2D2D2D',
                                                  fg='#00FF00',
                                                  insertbackground='white')
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
    
    def create_section(self, parent, title):
        """Crée une section avec titre"""
        container = tk.Frame(parent, bg=self.colors['bg'])
        container.pack(fill=tk.BOTH, expand=True, pady=10)
        
        title_label = tk.Label(container,
                              text=title,
                              font=('Segoe UI', 14, 'bold'),
                              bg=self.colors['bg'],
                              fg=self.colors['text'])
        title_label.pack(anchor='w', padx=5, pady=5)
        
        content = tk.Frame(container, bg='white', relief=tk.RAISED, borderwidth=1)
        content.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        return content
    
    def check_tesseract(self):
        """Vérifie si Tesseract est installé"""
        if not configure_tesseract():
            messagebox.showerror(
                "Tesseract OCR manquant",
                "Tesseract OCR n'est pas installé.\n\n"
                "Téléchargez-le depuis:\n"
                "https://github.com/UB-Mannheim/tesseract/wiki"
            )
            self.start_btn.config(state=tk.DISABLED)
        else:
            self.log("✅ Tesseract OCR détecté et configuré")
    
    def browse_pdf_folder(self):
        """Parcourir pour sélectionner le dossier PDF"""
        folder = filedialog.askdirectory(title="Sélectionner le dossier contenant les PDFs")
        if folder:
            self.pdf_folder.set(folder)
            if not self.output_folder.get():
                self.output_folder.set(folder)
            self.load_pdfs()
    
    def browse_output_folder(self):
        """Parcourir pour sélectionner le dossier de sortie"""
        folder = filedialog.askdirectory(title="Sélectionner le dossier de sortie")
        if folder:
            self.output_folder.set(folder)
    
    def load_pdfs(self):
        """Charge la liste des PDFs"""
        folder = Path(self.pdf_folder.get())
        pdf_files = sorted(folder.glob('*.pdf'))
        
        # Nettoyer la frame
        for widget in self.pdf_list_frame.winfo_children():
            widget.destroy()
        
        if not pdf_files:
            tk.Label(self.pdf_list_frame,
                    text="Aucun fichier PDF trouvé dans ce dossier",
                    font=('Segoe UI', 10),
                    fg='red',
                    bg='white').pack(pady=20)
            return
        
        self.log(f"📂 {len(pdf_files)} PDF(s) trouvé(s)")
        
        # Créer les widgets pour chaque PDF
        for pdf_path in pdf_files:
            self.create_pdf_widget(pdf_path)
    
    def create_pdf_widget(self, pdf_path):
        """Crée le widget pour un PDF"""
        pdf_frame = tk.Frame(self.pdf_list_frame, bg='white', relief=tk.GROOVE, borderwidth=1)
        pdf_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # En-tête
        header = tk.Frame(pdf_frame, bg=self.colors['bg_dark'])
        header.pack(fill=tk.X)
        
        tk.Label(header,
                text=f"📄 {pdf_path.name}",
                font=('Segoe UI', 10, 'bold'),
                bg=self.colors['bg_dark'],
                anchor='w').pack(side=tk.LEFT, padx=10, pady=5)
        
        try:
            doc = fitz.open(pdf_path)
            total_pages = len(doc)
            doc.close()
            
            tk.Label(header,
                    text=f"{total_pages} pages",
                    font=('Segoe UI', 9),
                    fg=self.colors['text_light'],
                    bg=self.colors['bg_dark']).pack(side=tk.LEFT, padx=10)
        except:
            total_pages = 0
        
        # Sélection des pages
        pages_frame = tk.Frame(pdf_frame, bg='white')
        pages_frame.pack(fill=tk.X, padx=10, pady=10)
        
        tk.Label(pages_frame,
                text="Pages à extraire:",
                font=('Segoe UI', 9),
                bg='white').pack(side=tk.LEFT, padx=5)
        
        pages_entry = tk.Entry(pages_frame, width=30, font=('Segoe UI', 9))
        pages_entry.pack(side=tk.LEFT, padx=5)
        pages_entry.insert(0, "all")
        
        tk.Label(pages_frame,
                text="(ex: 1,3,5 ou 1-5 ou 'all')",
                font=('Segoe UI', 8),
                fg=self.colors['text_light'],
                bg='white').pack(side=tk.LEFT, padx=5)
        
        self.selected_pdfs[str(pdf_path)] = {
            'path': pdf_path,
            'total_pages': total_pages,
            'entry': pages_entry
        }
    
    def parse_page_selection(self, selection: str, total_pages: int) -> list:
        """Parse la sélection de pages"""
        if selection.lower() == 'all':
            return list(range(1, total_pages + 1))
        
        pages = set()
        for part in selection.split(','):
            part = part.strip()
            if '-' in part:
                start, end = map(int, part.split('-'))
                pages.update(range(start, end + 1))
            else:
                pages.add(int(part))
        
        return sorted([p for p in pages if 1 <= p <= total_pages])
    
    def log(self, message):
        """Ajoute un message aux logs"""
        self.log_queue.put(message)
    
    def update_logs(self):
        """Met à jour l'affichage des logs"""
        try:
            while True:
                message = self.log_queue.get_nowait()
                self.log_text.insert(tk.END, f"{datetime.now().strftime('%H:%M:%S')} - {message}\n")
                self.log_text.see(tk.END)
        except queue.Empty:
            pass
        
        self.root.after(100, self.update_logs)
    
    def start_extraction(self):
        """Démarre l'extraction"""
        if not self.pdf_folder.get():
            messagebox.showwarning("Attention", "Veuillez sélectionner un dossier PDF")
            return
        
        if not self.selected_pdfs:
            messagebox.showwarning("Attention", "Aucun PDF sélectionné")
            return
        
        self.processing = True
        self.start_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        self.progress.start()
        
        # Lancer l'extraction dans un thread séparé
        thread = threading.Thread(target=self.run_extraction, daemon=True)
        thread.start()
    
    def stop_extraction(self):
        """Arrête l'extraction"""
        self.processing = False
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.progress.stop()
        self.log("⏹️ Extraction arrêtée par l'utilisateur")
    
    def run_extraction(self):
        """Exécute l'extraction"""
        try:
            self.log("="*60)
            self.log("🚀 Démarrage de l'extraction")
            self.log("="*60)
            
            # Étape 1: Conversion PDF → Images
            self.log("\n📄 ÉTAPE 1: Conversion des PDFs en images")
            
            output_folder = self.output_folder.get() or self.pdf_folder.get()
            images_folder = Path(output_folder) / "images_extraites"
            images_folder.mkdir(parents=True, exist_ok=True)
            
            converter = PDFToImageConverter(
                self.pdf_folder.get(),
                str(images_folder),
                self.dpi_var.get()
            )
            
            total_images = 0
            
            for pdf_key, pdf_data in self.selected_pdfs.items():
                if not self.processing:
                    break
                
                pdf_path = pdf_data['path']
                pages_str = pdf_data['entry'].get()
                
                self.log(f"\n📄 Traitement: {pdf_path.name}")
                
                try:
                    pages = self.parse_page_selection(pages_str, pdf_data['total_pages'])
                    self.log(f"   Pages sélectionnées: {pages}")
                    
                    num = converter.convert_pages(pdf_path, pages)
                    total_images += num
                    self.log(f"   ✅ {num} image(s) créée(s)")
                    
                except Exception as e:
                    self.log(f"   ❌ Erreur: {e}")
            
            self.log(f"\n✅ Conversion terminée: {total_images} images créées")
            
            if total_images == 0 or not self.processing:
                self.finish_extraction()
                return
            
            # Étape 2: Extraction IATA
            self.log("\n📊 ÉTAPE 2: Extraction des données IATA")
            
            image_files = sorted(images_folder.glob('*.png'))
            self.log(f"   {len(image_files)} image(s) à traiter")
            
            all_dfs = []
            
            for i, img_path in enumerate(image_files, 1):
                if not self.processing:
                    break
                
                self.log(f"\n[{i}/{len(image_files)}] 📥 {img_path.name}")
                
                try:
                    extractor = IATAExtractorComplete(str(img_path))
                    df = extractor.extract()
                    
                    if not df.empty:
                        all_dfs.append(df)
                        self.log(f"   ✅ {len(df)} lignes extraites")
                    else:
                        self.log(f"   ⚠️ Aucune donnée trouvée")
                        
                except Exception as e:
                    self.log(f"   ❌ Erreur: {e}")
            
            if not all_dfs:
                self.log("\n❌ Aucune donnée extraite")
                self.finish_extraction()
                return
            
            # Fusion et export
            self.log("\n💾 ÉTAPE 3: Génération des fichiers Excel")
            
            df_iata = pd.concat(all_dfs, ignore_index=True)
            df_accounting = transform_to_accounting_format(df_iata)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            file1 = Path(output_folder) / f"1_IATA_Extraction_Complete_{timestamp}.xlsx"
            file2 = Path(output_folder) / f"2_Format_Comptabilite_{timestamp}.xlsx"
            
            df_iata.to_excel(file1, index=False, engine='openpyxl')
            df_accounting.to_excel(file2, index=False, engine='openpyxl')
            
            self.log(f"\n✅ Fichier 1: {file1.name}")
            self.log(f"   📊 {len(df_iata)} lignes × {len(df_iata.columns)} colonnes")
            
            self.log(f"\n✅ Fichier 2: {file2.name}")
            self.log(f"   📊 {len(df_accounting)} lignes × {len(df_accounting.columns)} colonnes")
            
            # Statistiques
            self.log("\n📈 STATISTIQUES:")
            self.log(f"   ✈️ Airlines: {list(df_iata['AIRLINE'].unique())}")
            self.log(f"   🏢 Fournisseurs: {list(df_iata['FOURNISSEUR'].unique())}")
            
            if 'WEIGHT' in df_iata.columns:
                self.log(f"   ⚖️ Poids total: {df_iata['WEIGHT'].sum():,.2f} kg")
            
            if 'NET_AMOUNT_PAYABLE' in df_iata.columns:
                self.log(f"   💰 Montant total: {df_iata['NET_AMOUNT_PAYABLE'].sum():,.2f} MAD")
            
            self.log("\n" + "="*60)
            self.log("🎉 EXTRACTION TERMINÉE AVEC SUCCÈS!")
            self.log("="*60)
            
            # Message de succès
            self.root.after(0, lambda: messagebox.showinfo(
                "Succès",
                f"Extraction terminée!\n\n"
                f"📊 {len(df_iata)} lignes extraites\n"
                f"📁 Fichiers créés dans: {output_folder}"
            ))
            
        except Exception as e:
            self.log(f"\n❌ ERREUR FATALE: {e}")
            import traceback
            self.log(traceback.format_exc())
            
            self.root.after(0, lambda: messagebox.showerror(
                "Erreur",
                f"Une erreur est survenue:\n{e}"
            ))
        
        finally:
            self.finish_extraction()
    
    def finish_extraction(self):
        """Termine l'extraction"""
        self.processing = False
        self.root.after(0, lambda: self.start_btn.config(state=tk.NORMAL))
        self.root.after(0, lambda: self.stop_btn.config(state=tk.DISABLED))
        self.root.after(0, lambda: self.progress.stop())

# ============================================================================= 
# POINT D'ENTRÉE
# ============================================================================= 

def main():
    """Point d'entrée principal"""
    root = tk.Tk()
    app = IATAExtractorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()