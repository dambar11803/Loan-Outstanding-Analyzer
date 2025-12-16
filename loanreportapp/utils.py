import math
import pandas as pd

def format_nominee(Nominee):
    if Nominee is None:
        return ""
    elif isinstance(Nominee, str) and Nominee.strip().upper() == "NAN":
        return ""
    elif isinstance(Nominee, float):
        if math.isnan(Nominee):
            return ""
        else:
            return str(int(Nominee))  # Convert float to int, then to string
    elif isinstance(Nominee, int):
        return str(Nominee)  # Convert int to string
    else:
        return ""  # Handle any other types

##MOBILE NO. FORMAT
def format_mobileno(mobile):
    if pd.isna(mobile) or str(mobile).strip().lower() in ['nan', 'none', '']:
        return ''
    return str(mobile).strip()[:10]  # First 10 characters 

## CALCULATE TOTALS 

def calculate_totals(df):
    """
    Calculates total_int, total_intos, and total_dues from the provided DataFrame.

    Args:
        df (pd.DataFrame): The input DataFrame with required columns.

    Returns:
        tuple: A tuple containing (total_int, total_intos, total_dues)
    """
    total_int = df['NormalInt'].sum() if 'NormalInt' in df.columns else 0
    total_int = round(total_int, 2)

    if 'PenalInt' in df.columns and 'IntOnInt' in df.columns:
        df['TotalDues'] = round(df['PenalInt'] + df['IntOnInt'], 2)
        total_dues = round(df['TotalDues'].sum(), 2)
    else:
        total_dues = 0

    df['IntOs'] = pd.to_numeric(df['IntOs'], errors='coerce').fillna(0) 
    total_intos = df['IntOs'].sum() if 'IntOs' in df.columns else 0
    total_intos = round(total_intos, 2)

    return total_int, total_intos, total_dues
