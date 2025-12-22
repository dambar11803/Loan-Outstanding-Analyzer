from django.shortcuts import render, redirect 
from . forms import ExcelFileForm, EMICalculatorForm
from django.core.files.uploadedfile import InMemoryUploadedFile
import pandas as pd 
import math
import logging
from io import BytesIO
from django.urls import reverse 
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist 
from django.http import HttpResponse 
import io  
from . import utils 
from django.contrib import messages



# Global variable to store the current session's data (in-memory)
current_session_data = {
    'df': None,
    'upload_time': None
}

def upload_excel_file(request):
    """
    Upload and validate Excel file. Checks if DataFrame is empty and all required columns are present.
    """
    REQUIRED_COLUMNS = [
        'AcType', 'MainCode', 'Pro_Name', 'ClientCode', 'SantionDate',
        'FirmName', 'OpenDate', 'DueDate', 'Rate', 'Class', 'Status', 'TranDate', 'Today',
        'Limit', 'PANNumber', 'BlackList',
        'Balance', 'Nominee', 'Nominee Balance', 'MobileNo', 'NormalInt',
        'PenalInt', 'IntOnInt', 'IntOs'
    ]

    if request.method == 'POST':
        form = ExcelFileForm(request.POST, request.FILES)

        if form.is_valid():
            excel_file = request.FILES['file']

            try:
                # Read Excel file into DataFrame
                if isinstance(excel_file, InMemoryUploadedFile):
                    df = pd.read_excel(BytesIO(excel_file.read()), skiprows=1)
                else:
                    df = pd.read_excel(excel_file.temporary_file_path(), skiprows=1)

                # Check if DataFrame is empty
                if df.empty:
                    form.add_error('file', "Uploaded file is Empty/No Data.")
                    return render(request, 'index.html', {'form': form})

                # Check for missing required columns
                df_columns = df.columns.tolist()
                missing_columns = [col for col in REQUIRED_COLUMNS if col not in df_columns]

                if missing_columns:
                    form.add_error('file', f"Missing required column(s): {', '.join(missing_columns)}")
                    return render(request, 'index.html', {'form': form})

                # Clean and store the DataFrame
                df = clean_excel_file(df)
                current_session_data['df'] = df
                current_session_data['upload_time'] = timezone.now()

                return redirect('dashboard')

            except Exception as e:
                logging.error(f"Error processing Excel file: {e}")
                form.add_error('file', 'There was an error processing the uploaded Excel file.')

    else:
        form = ExcelFileForm()

    return render(request, 'index.html', {'form': form})


#Cleand the Data line Mobileno and Nominee
def clean_excel_file(df):
    """
    Clean and transform the uploaded DataFrame.
    """
    # Rename column if needed
    if 'Nominee Balance' in df.columns:
        df.rename(columns={'Nominee Balance': 'NBalance'}, inplace=True)

    # Apply formatting utilities
    if 'Nominee' in df.columns:
        df['Nominee'] = df['Nominee'].apply(utils.format_nominee)

    if 'MobileNo' in df.columns:
        df['MobileNo'] = df['MobileNo'].apply(utils.format_mobileno)

    # Create new computed column: TotalDues = PenalInt + IntOnInt
    if 'PenalInt' in df.columns and 'IntOnInt' in df.columns:
        df['TotalDues'] = round(df['PenalInt'] + df['IntOnInt'], 2)
    return df


def clear_session(request):
    """Clear the in-memory data"""
    global current_session_data
    current_session_data = {
        'df': None,
        'upload_time': None
    }
    return redirect('upload_excel_file')
 
##DASHBOARD
def dashboard(request):
    df = current_session_data.get('df')

    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Remove duplicates by MainCode
    unique_clients_df = df.drop_duplicates(subset='MainCode')
    total_clients = len(unique_clients_df)

    # Sum total loan balance
    total_balance = abs(unique_clients_df['Balance'].sum())

    # Filtered categories
    expired_df = df[df['Status'] == 'Expired'].drop_duplicates(subset='MainCode')
    good_df = df[df['Class'] == 'GOOD'].drop_duplicates(subset='MainCode')
    bad_df = df[df['Class'] == 'BAD'].drop_duplicates(subset='MainCode')
    watchlist_df = df[df['Class'] == 'WATCH_LIST'].drop_duplicates(subset='MainCode')
    sub_df = df[df['Class'] == 'SUB'].drop_duplicates(subset='MainCode')
    doubt_df = df[df['Class'] == 'DOUBT'].drop_duplicates(subset='MainCode')

    # Client counts
    expired_clients = len(expired_df)
    good_clients = len(good_df)
    bad_clients = len(bad_df)
    watchlist_clients = len(watchlist_df)
    sub_clients = len(sub_df)
    doubt_clients = len(doubt_df)

    # Loan balances per category
    expired_balance = abs(expired_df['Balance'].sum())
    good_balance = abs(good_df['Balance'].sum())
    bad_balance = abs(bad_df['Balance'].sum())
    watchlist_balance = abs(watchlist_df['Balance'].sum())
    sub_balance = abs(sub_df['Balance'].sum())
    doubt_balance = abs(doubt_df['Balance'].sum())

    # Pie chart: all clients by AcType
    ac_type_counts = unique_clients_df['AcType'].value_counts().to_dict()

    # Doughnut chart: expired by AcType
    expired_by_ac_type = expired_df['AcType'].value_counts().to_dict()

    # Watchlist and Bad clients by AcType
    watchlist_by_ac_type = watchlist_df['AcType'].value_counts().to_dict()
    bad_by_ac_type = bad_df['AcType'].value_counts().to_dict()
    sub_by_ac_type = sub_df['AcType'].value_counts().to_dict()
    doubt_by_ac_type = doubt_df['AcType'].value_counts().to_dict()

    # NPA Calculation
    provisions = {
        'GOOD': 0.01,
        'WATCH_LIST': 0.05,
        'SUB': 0.25,
        'DOUBT': 0.50,
        'BAD': 1.00
    }

    total_outstanding = 0.0
    total_npa = 0.0

    for cls, rate in provisions.items():
        class_df = df[df['Class'] == cls]
        class_balance = abs(class_df['Balance'].sum())
        total_outstanding += class_balance
        total_npa += class_balance * rate

    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding else 0.0 
    npa_balance = round((total_npa / total_outstanding),2)

    context = {
        # Counts
        'total_clients': total_clients,
        'expired_clients': expired_clients,
        'good_clients': good_clients,
        'bad_clients': bad_clients,
        'watchlist_clients': watchlist_clients,
        'sub_clients': sub_clients,
        'doubt_clients': doubt_clients,

        # Balances
        'total_balance': total_balance,
        'expired_balance': expired_balance,
        'good_balance': good_balance,
        'bad_balance': bad_balance,
        'watchlist_balance': watchlist_balance,
        'sub_balance': sub_balance,
        'doubt_balance': doubt_balance,

        # NPA
        'npa_percent': npa_percent,
        'npa_balance': npa_balance,

        # Charts
        'ac_type_counts': ac_type_counts,
        'expired_by_ac_type': expired_by_ac_type,
        'watchlist_by_ac_type': watchlist_by_ac_type,
        'bad_by_ac_type': bad_by_ac_type,
        'substandard_by_ac_type': sub_by_ac_type,
        'doubtful_by_ac_type': doubt_by_ac_type
    }

    return render(request, 'dashboard.html', context)

##Total Clients
def all_clients_view(request):
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')
    
    # Dropdown counts (for all AcTypes)
    ac_type_counts = df['AcType'].value_counts().to_dict()

    # Apply AcType filter if selected
    filtered_df = df.copy()
    if selected_ac_type:
        filtered_df = df[df['AcType'] == selected_ac_type]

    # Drop duplicate MainCode if each client should appear only once
    filtered_clients = filtered_df.drop_duplicates(subset=['MainCode'])

    # Convert to list of dicts for rendering
    client_list = filtered_clients.to_dict(orient='records')

    # Account summary: total accounts per AcType (as list of dicts)
    unique_clients = df.drop_duplicates(subset=['MainCode'])
    account_summary = unique_clients['AcType'].value_counts().reset_index()
    account_summary_list = account_summary.rename(columns={'index': 'AcType', 'AcType': 'TotalAccounts'}).to_dict('records')

    return render(request, 'all_clients.html', {
        'clients': client_list,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_summary': account_summary_list,
        'half': len(account_summary_list) // 2
    })
    
# View: Expired Clients
def expired_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to Expired clients (capital E, lowercase rest)
    expired_df = df[df['Status'] == 'Expired'].copy()

    # All account type counts
    total_counts = df['AcType'].value_counts().to_dict()
    expired_counts = expired_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'expired': expired_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter only ac_types where expired count > 0
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['expired'] > 0
    }

    # Total number of expired clients across all account types
    total_expired_clients = len(expired_df)

    # Optional filtering by account type
    if selected_ac_type:
        expired_df = expired_df[expired_df['AcType'] == selected_ac_type].copy()

    # Convert to list of dictionaries
    expired_clients = expired_df.to_dict(orient='records')

    # Calculate totals
    total_limit = round(expired_df['Limit'].sum(), 2) if len(expired_df) > 0 else 0
    total_balance = round(expired_df['Balance'].sum(), 2) if len(expired_df) > 0 else 0
    total_penal = round(expired_df['PenalInt'].sum(), 2) if len(expired_df) > 0 else 0
    total_int = round(expired_df['NormalInt'].sum(), 2) if len(expired_df) > 0 else 0
    total_intos = round(expired_df['IntOs'].sum(), 2) if len(expired_df) > 0 else 0

    context = {
        'clients': expired_clients,
        'total_limit': total_limit,
        'total_balance': total_balance,
        'total_penal': total_penal,
        'total_int': total_int,
        'total_intos': total_intos,
        'selected_ac_type': selected_ac_type,
        'filtered_account_stats': filtered_account_stats,
        'total_expired_clients': total_expired_clients,
    }

    return render(request, 'expired_clients.html', context)

def ok_clients(request):
    """
    View to display 'GOOD' clients filtered by account type.
    Calculates totals and statistics from the uploaded Excel data.
    """
    df = current_session_data.get('df')

    # Redirect if no data exists
    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Initialize variables
    good_clients = []
    total_intos = 0.0
    total_balance = round(df['Balance'].sum(), 2)
    total_limit = round(df['Limit'].sum(), 2)
    total_int = round(df['NormalInt'].sum(), 2)
    total_penal = round(df['PenalInt'].sum(), 2)
    ac_type_counts = {}
    account_stats = {}
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter GOOD clients
    good_df = df[df['Class'] == 'GOOD']

    # Populate dropdown counts
    ac_type_counts = good_df['AcType'].value_counts().to_dict()

    # Compute overall and GOOD counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    good_counts = good_df['AcType'].value_counts().to_dict()

    # Account statistics (total and good)
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'good': good_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Apply filter if a specific account type is selected
    if selected_ac_type:
        good_df = good_df[good_df['AcType'] == selected_ac_type]

    # Prepare client data and recalculate totals for filtered data
    good_clients = good_df.to_dict(orient='records')
    total_intos = round(good_df['IntOs'].sum(), 2)
    total_balance = round(good_df['Balance'].sum(), 2)
    total_limit = round(good_df['Limit'].sum(), 2)
    total_int = round(good_df['NormalInt'].sum(), 2)
    total_penal = round(good_df['PenalInt'].sum(), 2)

    # Include only account types where GOOD clients exist
    filtered_account_stats = {
        ac_type: stats
        for ac_type, stats in account_stats.items()
        if stats['good'] > 0
    }

    # Render template with context
    return render(request, 'ok_clients.html', {
        'clients': good_clients,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'total_balance': total_balance,
        'total_limit': total_limit,
        'total_int': total_int,
        'total_penal': total_penal
    })
    

# WATCHLIST CLIENTS
def watchlist_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to WATCH_LIST clients
    watchlist_df = df[df['Class'] == 'WATCH_LIST']

    # Count for dropdown
    ac_type_counts = watchlist_df['AcType'].value_counts().to_dict()

    # All account type counts
    total_counts = df['AcType'].value_counts().to_dict()
    watchlist_counts = watchlist_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'watchlist': watchlist_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Optional filtering
    if selected_ac_type:
        watchlist_df = watchlist_df[watchlist_df['AcType'] == selected_ac_type]

    watchlist_clients = watchlist_df.to_dict(orient='records')
    total_intos = round(watchlist_df['IntOs'].sum(), 2)

    # Filter only ac_types where watchlist count > 0
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['watchlist'] > 0
    }

    # ✅ Total number of watchlist clients across all account types
    total_watchlist_clients = sum(watchlist_counts.values())

    return render(request, 'watchlist_clients.html', {
        'clients': watchlist_clients,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'total_watchlist_clients': total_watchlist_clients,  # 🔥 Key addition
    })

    
##BADLIST CLIENTS 
def badlist_clients(request):
    # Get data from session or custom storage
    df = current_session_data.get('df')

    # Handle missing or empty data safely
    if df is None or df.empty:
        messages.error(request, "No data available. Please upload a valid Excel file.")
        return redirect('upload_excel_file')  # change to your upload page URL name

    # Proceed only if df is valid
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter bad clients
    bad_df = df[df['Class'] == 'BAD']

    # Calculating Totals
    total_int, total_intos, total_dues = utils.calculate_totals(bad_df)

    # Account type counts for dropdown
    ac_type_counts = bad_df['AcType'].value_counts().to_dict()

    # Total and bad client counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    bad_counts = bad_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'bad_clients': bad_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter by selected account type if provided
    if selected_ac_type:
        bad_df = bad_df[bad_df['AcType'] == selected_ac_type]
        total_int = round(bad_df['NormalInt'].sum(), 2)
        total_dues = round(bad_df['TotalDues'].sum(), 2)

    # Prepare data for the template
    bad_clients_data = bad_df.to_dict(orient='records')
    total_bad_clients = sum(stats['bad_clients'] for stats in account_stats.values())

    context = {
        'account_stats': account_stats,
        'clients': bad_clients_data,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'total_int': total_int,
        'total_dues': total_dues,
        'total_bad_clients': total_bad_clients
    }

    return render(request, 'badlist_clients.html', context)


    
##DEFAULT CLIENTS
def default_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
        
    default_clients = []
    total_penalint = 0.0
    total_intonint = 0.0
    total_int = 0.0
    ac_type_counts = {}
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter clients with positive PenalInt or IntOnInt
    default_df = df[(df['PenalInt'] > 0) | (df['IntOnInt'] > 0)]
    
    # Remove rows where FirmName starts with a symbol
    default_df = default_df[~default_df['FirmName'].str.match(r'^\W', na=False)]
    
    # Count clients for each AcType category
    ac_type_counts = default_df['AcType'].value_counts().to_dict()
    
    # Format Nominee field and MobileNo
    df['Nominee'] = df['Nominee'].apply(utils.format_nominee)
    df['MobileNo'] = df['MobileNo'].apply(utils.format_mobileno)
    
    # Total Calculation (full dataset)
    total_penalint = round(df['PenalInt'].sum(), 2)
    total_intonint = round(df['IntOnInt'].sum(), 2)
    total_int = round(df['NormalInt'].sum(), 2)
    
    # Apply AcType filter if selected
    if selected_ac_type:
        default_df = default_df[default_df['AcType'] == selected_ac_type]
    
    # Get filtered client records and recalculate totals for filtered set
    default_clients = default_df.to_dict(orient='records')
    total_penalint = round(default_df['PenalInt'].sum(), 2)
    total_intonint = round(default_df['IntOnInt'].sum(), 2)
    total_int = round(default_df['NormalInt'].sum(), 2)

    return render(request, 'default_clients.html', {
        'clients': default_clients,
        'total_penalint': total_penalint,
        'total_intonint': total_intonint,
        'total_int': total_int,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type
    })
   
    
#DOUBT CLIENTS
def doubt_clients(request):
    # Get data from session or custom storage
    df = current_session_data.get('df')  # Ensure current_session_data is defined or injected
    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Ensure 'IntOs' is numeric
    df['IntOs'] = pd.to_numeric(df['IntOs'], errors='coerce').fillna(0)

    # Get selected account type from query parameters
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter doubtful clients
    doubt_df = df[df['Class'] == 'DOUBT']

    # Determine if there are any doubt clients at all
    has_doubt_clients = not doubt_df.empty

    # Account type counts for dropdown
    ac_type_counts = doubt_df['AcType'].value_counts().to_dict()

    # Total and doubt client counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    doubt_counts = doubt_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'doubt_clients': doubt_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter by selected account type if provided
    if selected_ac_type:
        doubt_df = doubt_df[doubt_df['AcType'] == selected_ac_type]

    # Prepare data for the template
    doubt_clients_data = doubt_df.to_dict(orient='records')
    total_intos = round(doubt_df['IntOs'].sum(), 2)

    # Filter account stats with at least one doubt client
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['doubt_clients'] > 0
    }

    return render(request, 'doubt_clients.html', {
        'clients': doubt_clients_data,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'has_doubt_clients': has_doubt_clients,
    })


##SUB-STANDARD CLIENTS
def sub_clients(request):
    """Display sub-standard loan clients with optional account type filtering."""

    # Load the session-stored DataFrame
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Safely convert 'IntOs' to numeric and handle missing/invalid values
    df['IntOs'] = pd.to_numeric(df.get('IntOs', 0), errors='coerce').fillna(0)

    # Optional account type filter from the query string
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter records where 'Class' is 'SUB' (sub-standard clients)
    sub_df = df[df['Class'] == 'SUB']

    # Count sub-standard clients by account type
    sub_counts = sub_df['AcType'].value_counts().to_dict()

    # Count total clients by account type from the full dataset
    total_counts = df['AcType'].value_counts().to_dict()

    # Build summary statistics for each account type
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'sub_clients': sub_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Apply account type filter if one is selected
    if selected_ac_type:
        sub_df = sub_df[sub_df['AcType'] == selected_ac_type]

    # Prepare data for the template
    sub_clients_data = sub_df.to_dict(orient='records')
    total_intos = round(sub_df['IntOs'].sum(), 2)

    # Filter out account types with no sub-standard clients for dropdown/menu
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['sub_clients'] > 0
    }

    # Boolean flag to determine if sub-standard clients exist at all
    has_sub_clients = any(v['sub_clients'] > 0 for v in account_stats.values())

    # Render template with all required context
    return render(request, 'sub_clients.html', {
        'clients': sub_clients_data,
        'total_intos': total_intos,
        'ac_type_counts': sub_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'has_sub_clients': has_sub_clients,
    })

def calculate_npa(request):
    """
    Calculate Non-Performing Assets (NPA) by classification category.
    
    Args:
        request: Django HttpRequest object
        
    Returns:
        HttpResponse with NPA calculation results
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Classification definitions and their provision percentages
    classifications = ['GOOD', 'WATCH_LIST', 'SUB', 'DOUBT', 'BAD']
    provisions = {
        'GOOD': 0.01, 
        'WATCH_LIST': 0.05, 
        'SUB': 0.25, 
        'DOUBT': 0.50, 
        'BAD': 1.00
    }

    # Initialize data structures
    client_data = {}
    class_summary = {}
    total_outstanding = 0.0
    total_npa = 0.0

    # Calculate NPA for each classification
    for cls in classifications:
        # Filter clients by classification
        class_df = df[df['Class'] == cls]
        
        # Calculate class balance (absolute value)
        total_class_balance = abs(round(class_df['Balance'].sum(), 2))
        total_outstanding += total_class_balance
        
        # Calculate NPA provision for this class
        provision = provisions[cls]
        class_npa = round(total_class_balance * provision, 2)
        total_npa += class_npa

        # Store class summary data
        class_summary[cls] = {
            'balance': total_class_balance,
            'provision': provision,
            'npa': class_npa
        }

        # Store client records for this class
        client_data[cls] = class_df.to_dict(orient='records')

    # Final calculations
    total_npa = round(total_npa, 2)
    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding > 0 else 0.0

    return render(request, 'calculate_npa.html', {
        'client_data': client_data,
        'class_summary': class_summary,
        'total_outstanding': total_outstanding,
        'npa_outstanding': total_npa,
        'npa_percent': npa_percent,
        'total_os': total_outstanding,  # Duplicate of total_outstanding (consider removing)
    })   
    
## SEARCH FUNCTION 
def client_search(request):
    df = current_session_data.get('df')
    
    if df is None or df.empty:
        return redirect('upload_excel_file')
    
    search_query = request.GET.get('q', '').strip()  # Added strip() to remove whitespace
    
    # If search_query is empty, redirect back to the same page (do nothing)
    if not search_query:
        return redirect(request.META.get('HTTP_REFERER', 'client_search'))
    
    # Search both FirmName (case insensitive) and MainCode (exact match)
    results = df[
        df['FirmName'].str.contains(search_query, case=False, na=False) | 
        (df['MainCode'].astype(str) == search_query)
    ]
    # Remove duplicates and sort by FirmName
    results = results.drop_duplicates(subset='MainCode').sort_values('FirmName')
    results_count = len(results)
    
    context = {
        'search_query': search_query,
        'results': results.to_dict('records') if results is not None else None,
        'results_count': results_count,
        'all_clients_count': len(df.drop_duplicates(subset='MainCode'))
    }
    
    return render(request, 'client_search.html', context)

## QUATER BATCH 
def quarter_batch(request):
    batch_int = 0.0
    df = current_session_data.get('df')

    if not isinstance(df, pd.DataFrame) or df.empty:
        return redirect('upload_excel_file')
    
     # Convert AcType to string for consistent comparison
    df['AcType'] = df['AcType'].astype(str).str.strip()
    
    # Filter only AcType 02, 39, and 39.
    valid_ac_types = ['02', '39', '43']
    df = df[df['AcType'].isin(valid_ac_types)]
    
    # Get unique AcTypes from filtered data
    unique_ac_types = df['AcType'].dropna().unique().tolist()

    selected_ac_type = request.GET.get('ac_type', '')  # Get selected AcType from query string
    if selected_ac_type:
        df = df[df['AcType'] == selected_ac_type]

    result_clients = []

    for _, row in df.iterrows():
        if row['Status'] != 'OK':
            continue

        FirmName = row['FirmName']
        MainCode = row['MainCode']
        Nominee = row['Nominee']
        NBalance = row['NBalance']
        IntOs = row['IntOs']
        Limit = row['Limit']
        Balance = abs(row['Balance'])
        
        #Calculate BranchCode
        BranchCode = str(row['MainCode'])[:3]
        
        #Available Limit
        excess_limit = round((Limit - Balance),2) 
        
        if pd.isna([NBalance, IntOs, Limit, Balance]).any():
            continue

        batch_int = 0.0
        batchint_neg = 0.0
            
        if IntOs > NBalance:
            access_int = IntOs - NBalance
            remain_limit = Limit - Balance
            if remain_limit <= 99:
                continue
            elif remain_limit >= access_int:
                batch_int = round(access_int, 2)
                batchint_neg = -1 * batch_int 
            elif remain_limit < access_int:
                batch_int = round(remain_limit, 2)
                batchint_neg = -1 * batch_int        

        result_clients.append({
            'BranchCode': BranchCode,
            'FirmName': FirmName,
            'BatchInt': batch_int,
            'BatchInt_Neg': batchint_neg,
            'MainCode': MainCode,
            'Nominee': Nominee,
            'NBalance': NBalance,
            'Limit': Limit,
            'Balance': Balance,
            'IntOs': IntOs,
            'AcType': row['AcType'],
            'excess_limit': excess_limit
        })

    context = {
        'clients': result_clients,
        'unique_ac_types': unique_ac_types,
        'selected_ac_type': selected_ac_type,
    }
    return render(request, 'quarter_batch.html', context)

#EXPORT QUARTER BATCH
def export_quarter_batch(request):
    df = current_session_data.get('df') 
     # Convert AcType to string for consistent comparison
    df['AcType'] = df['AcType'].astype(str).str.strip()
    
    # Filter only AcType 02, 39, and 39.
    valid_ac_types = ['02', '39', '43']
    df = df[df['AcType'].isin(valid_ac_types)]
    
    # Get unique AcTypes from filtered data
    unique_ac_types = df['AcType'].dropna().unique().tolist()

    selected_ac_type = request.GET.get('ac_type', '')
    if selected_ac_type:
        df = df[df['AcType'] == selected_ac_type]

    export_rows = []

    for _, row in df.iterrows():
        if row['Status'] != 'OK':
            continue

        try:
            NBalance = row['NBalance']
            IntOs = row['IntOs']
            Limit = row['Limit']
            Balance = abs(row['Balance'])
            MainCode = row['MainCode']

            if pd.isna([NBalance, IntOs, Limit, Balance]).any():
                continue

            batch_int = 0
            batchint_neg = 0
            
            if IntOs > NBalance:
                access_int = IntOs - NBalance
                remain_limit = Limit - Balance
                if remain_limit <= 99:
                    continue
                elif remain_limit >= access_int:
                    batch_int = round(access_int, 2)
                    batchint_neg = -1 * batch_int 
                elif remain_limit < access_int:
                    batch_int = round(remain_limit, 2)
                    batchint_neg = -1 * batch_int 
             

                export_rows.append({
                    'BranchCode': str(row['MainCode'])[:3],
                    'MainCode': str(row['MainCode']),
                    'FirmName': row['FirmName'],
                    'Nominee': str(int(float(row['Nominee']))),
                    'BatchInt': batch_int,
                    'BatchInt_Neg': batchint_neg
                })

        except Exception:
            continue

    if not export_rows:
        return HttpResponse("No eligible clients to export.", status=204)

    # Construct Excel table structure to match HTML (forward + reverse rows)
    export_data = []
    for i, row in enumerate(export_rows, start=1):
        # Forward (TranCode 055)
        export_data.append({
            # 'sn': i,
            'BranchCode': row['BranchCode'],
            'MainCode': row['MainCode'],
            'Name': row['FirmName'],
            'TranCode': '055',
            'Amount': row['BatchInt_Neg'],
            'LcyAmount': row['BatchInt_Neg'],
            'Desc1': f"Transfer to {row['Nominee']}",
            'Desc2': "Quarter Interest Payment"
        })

    for i, row in enumerate(export_rows, start=1):
        # Reverse (TranCode 555)
        export_data.append({
            # 'sn': i,
            'BranchCode': row['BranchCode'],
            'MainCode': row['Nominee'],
            'Name': row['FirmName'],
            'TranCode': '555',
            'Amount': row['BatchInt'],
            'LcyAmount': row['BatchInt'],
            'Desc1': f"Transfer from {row['MainCode']}",
            'Desc2': "Quarter Interest Payment"
        })

    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    writer = pd.ExcelWriter(output, engine='xlsxwriter')
    export_df.to_excel(writer, index=False, sheet_name='QuarterBatch')

    # Optional: formatting column width
    worksheet = writer.sheets['QuarterBatch']
    for idx, col in enumerate(export_df.columns):
        worksheet.set_column(idx, idx, 20)

    writer.close()
    output.seek(0)

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=QuarterBatch.xlsx'
    return response 

##EMI Calculation Function
def calculate_emi(principal, rate, tenure):
    """
    Generate full EMI schedule showing principal & interest components monthly.
    """
    monthly_rate = rate / (12 * 100)
    emi = principal * monthly_rate * ((1 + monthly_rate) ** tenure) / (((1 + monthly_rate) ** tenure) - 1)
    balance = principal
    schedule = []

    for month in range(1, tenure + 1):
        interest_payment = balance * monthly_rate
        principal_payment = emi - interest_payment
        balance -= principal_payment
        balance = max(0, balance)  # Prevent negative balance due to rounding

        schedule.append({
            'month': month,
            'emi': round(emi, 2),
            'principal_payment': round(principal_payment, 2),
            'interest_payment': round(interest_payment, 2),
            'remaining_balance': round(balance, 2)
        })

    total_payment = emi * tenure
    total_interest = total_payment - principal

    summary = {
        'emi': round(emi, 2),
        'total_payment': round(total_payment, 2),
        'total_interest': round(total_interest, 2),
        'principal': round(principal, 2),
    }

    return summary, schedule

def emi_view(request):
    emi_data = None
    schedule = None
    if request.method == 'POST':
        form = EMICalculatorForm(request.POST)
        if form.is_valid():
            principal = form.cleaned_data['principal']
            rate = form.cleaned_data['rate']
            tenure = form.cleaned_data['tenure']
            emi_data, schedule = calculate_emi(principal, rate, tenure)
    else:
        form = EMICalculatorForm()

    return render(request, 'emi_form.html', {
        'form': form,
        'emi_data': emi_data,
        'schedule': schedule
    })
         

#Download NPA Report as excel file
def export_npa_report(request):
    """
    Export NPA Classification Report to Excel
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Classification definitions and their provision percentages
    classifications = ['GOOD', 'WATCH_LIST', 'SUB', 'DOUBT', 'BAD']
    provisions = {
        'GOOD': 0.01, 
        'WATCH_LIST': 0.05, 
        'SUB': 0.25, 
        'DOUBT': 0.50, 
        'BAD': 1.00
    }

    # Initialize data structures
    export_data = []
    total_outstanding = 0.0
    total_npa = 0.0

    # Calculate NPA for each classification
    for idx, cls in enumerate(classifications, start=1):
        # Filter clients by classification
        class_df = df[df['Class'] == cls]
        
        # Calculate class balance (absolute value)
        total_class_balance = abs(round(class_df['Balance'].sum(), 2))
        total_outstanding += total_class_balance
        
        # Calculate NPA provision for this class
        provision = provisions[cls]
        class_npa = round(total_class_balance * provision, 2)
        total_npa += class_npa

        # Add row to export data
        export_data.append({
            'S.N': idx,
            'Class': cls,
            'Total Loan Outstanding': total_class_balance,
            'Provision Rate': provision,
            'Provisioned Amount': class_npa
        })

    # Add total row
    export_data.append({
        'S.N': '',
        'Class': 'Total',
        'Total Loan Outstanding': round(total_outstanding, 2),
        'Provision Rate': '',
        'Provisioned Amount': round(total_npa, 2)
    })

    # Add NPA percentage row
    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding > 0 else 0.0
    export_data.append({
        'S.N': '',
        'Class': 'Total NPA %',
        'Total Loan Outstanding': '',
        'Provision Rate': '',
        'Provisioned Amount': f"{npa_percent}%"
    })

    # Create DataFrame
    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        export_df.to_excel(writer, index=False, sheet_name='NPA Report')
        
        # Get workbook and worksheet objects
        workbook = writer.book
        worksheet = writer.sheets['NPA Report']
        
        # Define formats
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#D6EAF8',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })
        
        total_format = workbook.add_format({
            'bold': True,
            'border': 1,
            'align': 'center'
        })
        
        npa_format = workbook.add_format({
            'bold': True,
            'bg_color': '#D6EAF8',
            'border': 1,
            'align': 'center'
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'center'
        })
        
        # Set column widths
        worksheet.set_column('A:A', 8)   # S.N
        worksheet.set_column('B:B', 20)  # Class
        worksheet.set_column('C:C', 25)  # Total Loan Outstanding
        worksheet.set_column('D:D', 18)  # Provision Rate
        worksheet.set_column('E:E', 22)  # Provisioned Amount
        
        # Apply header format
        for col_num, value in enumerate(export_df.columns.values):
            worksheet.write(0, col_num, value, header_format)
        
        # Apply cell formats to data rows
        for row_num in range(1, len(export_data) - 1):  # Exclude total and NPA% rows
            for col_num in range(len(export_df.columns)):
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], cell_format)
        
        # Apply total row format
        total_row = len(export_data) - 1
        for col_num in range(len(export_df.columns)):
            worksheet.write(total_row, col_num, export_df.iloc[total_row - 1, col_num], total_format)
        
        # Apply NPA% row format
        npa_row = len(export_data)
        for col_num in range(len(export_df.columns)):
            worksheet.write(npa_row, col_num, export_df.iloc[total_row, col_num], npa_format)

    output.seek(0)

    # Create HTTP response
    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=NPA_Classification_Report.xlsx'
    
    return response  

def export_expired_clients(request):
    """
    Export Expired Clients Report to Excel
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to Expired clients
    expired_df = df[df['Status'] == 'Expired'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        expired_df = expired_df[expired_df['AcType'] == selected_ac_type].copy()

    # Check if there are any expired clients
    if len(expired_df) == 0:
        return HttpResponse("No expired clients to export.", status=204)

    # Prepare export data
    export_data = []
    for idx, row in expired_df.iterrows():
        export_data.append({
            'S.N': len(export_data) + 1,
            'AcType': row['AcType'],
            'Firm Name': row['FirmName'],
            'Main Code': row['MainCode'],
            'Limit': round(row['Limit'], 2),
            'Balance': round(row['Balance'], 2),
            'Mobile No.': row['MobileNo'],
            'Due Date': row['DueDate'],
            'Total Penal': round(row['PenalInt'], 2),
            'Normal Int': round(row['NormalInt'], 2),
            'IntOs': round(row['IntOs'], 2)
        })

    # Add totals row
    export_data.append({
        'S.N': '',
        'AcType': '',
        'Firm Name': '',
        'Main Code': 'Total',
        'Limit': round(expired_df['Limit'].sum(), 2),
        'Balance': round(expired_df['Balance'].sum(), 2),
        'Mobile No.': '',
        'Due Date': '',
        'Total Penal': round(expired_df['PenalInt'].sum(), 2),
        'Normal Int': round(expired_df['NormalInt'].sum(), 2),
        'IntOs': round(expired_df['IntOs'].sum(), 2)
    })

    # Create DataFrame
    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        export_df.to_excel(writer, index=False, sheet_name='Expired Clients')
        
        # Get workbook and worksheet objects
        workbook = writer.book
        worksheet = writer.sheets['Expired Clients']
        
        # Define formats
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#F8F9FA',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })
        
        total_format = workbook.add_format({
            'bold': True,
            'bg_color': '#E9ECEF',
            'border': 1,
            'align': 'center'
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'center'
        })
        
        number_format = workbook.add_format({
            'border': 1,
            'align': 'right',
            'num_format': '#,##0.00'
        })
        
        # Set column widths
        worksheet.set_column('A:A', 8)   # S.N
        worksheet.set_column('B:B', 12)  # AcType
        worksheet.set_column('C:C', 30)  # Firm Name
        worksheet.set_column('D:D', 15)  # Main Code
        worksheet.set_column('E:E', 15)  # Limit
        worksheet.set_column('F:F', 15)  # Balance
        worksheet.set_column('G:G', 15)  # Mobile No.
        worksheet.set_column('H:H', 12)  # Due Date
        worksheet.set_column('I:I', 15)  # Total Penal
        worksheet.set_column('J:J', 15)  # Normal Int
        worksheet.set_column('K:K', 15)  # IntOs
        
        # Apply header format
        for col_num, value in enumerate(export_df.columns.values):
            worksheet.write(0, col_num, value, header_format)
        
        # Apply cell formats to data rows (excluding total row)
        for row_num in range(len(export_data) - 1):
            # S.N, AcType, Firm Name, Main Code, Mobile No., Due Date
            for col_num in [0, 1, 2, 3, 6, 7]:
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], cell_format)
            
            # Numeric columns: Limit, Balance, Total Penal, Normal Int, IntOs
            for col_num in [4, 5, 8, 9, 10]:
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], number_format)
        
        # Apply total row format
        total_row_num = len(export_data)
        for col_num in range(len(export_df.columns)):
            if col_num in [4, 5, 8, 9, 10]:  # Numeric columns
                worksheet.write(total_row_num, col_num, export_df.iloc[len(export_data) - 1, col_num], total_format)
            else:
                worksheet.write(total_row_num, col_num, export_df.iloc[len(export_data) - 1, col_num], total_format)

    output.seek(0)

    # Create filename with optional filter info
    filename = 'Expired_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type}'
    filename += '.xlsx'

    # Create HTTP response
    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    
    return response 

##download watchlist clients
from django.shortcuts import render, redirect 
from . forms import ExcelFileForm, EMICalculatorForm
from django.core.files.uploadedfile import InMemoryUploadedFile
import pandas as pd 
import math
import logging
from io import BytesIO
from django.urls import reverse 
from django.utils import timezone
from django.core.exceptions import ObjectDoesNotExist 
from django.http import HttpResponse 
import io  
from . import utils 
from django.contrib import messages



# Global variable to store the current session's data (in-memory)
current_session_data = {
    'df': None,
    'upload_time': None
}

def upload_excel_file(request):
    """
    Upload and validate Excel file. Checks if DataFrame is empty and all required columns are present.
    """
    REQUIRED_COLUMNS = [
        'AcType', 'MainCode', 'Pro_Name', 'ClientCode', 'SantionDate',
        'FirmName', 'OpenDate', 'DueDate', 'Rate', 'Class', 'Status', 'TranDate', 'Today',
        'Limit', 'PANNumber', 'BlackList',
        'Balance', 'Nominee', 'Nominee Balance', 'MobileNo', 'NormalInt',
        'PenalInt', 'IntOnInt', 'IntOs'
    ]

    if request.method == 'POST':
        form = ExcelFileForm(request.POST, request.FILES)

        if form.is_valid():
            excel_file = request.FILES['file']

            try:
                # Read Excel file into DataFrame
                if isinstance(excel_file, InMemoryUploadedFile):
                    df = pd.read_excel(BytesIO(excel_file.read()), skiprows=1)
                else:
                    df = pd.read_excel(excel_file.temporary_file_path(), skiprows=1)

                # Check if DataFrame is empty
                if df.empty:
                    form.add_error('file', "Uploaded file is Empty/No Data.")
                    return render(request, 'index.html', {'form': form})

                # Check for missing required columns
                df_columns = df.columns.tolist()
                missing_columns = [col for col in REQUIRED_COLUMNS if col not in df_columns]

                if missing_columns:
                    form.add_error('file', f"Missing required column(s): {', '.join(missing_columns)}")
                    return render(request, 'index.html', {'form': form})

                # Clean and store the DataFrame
                df = clean_excel_file(df)
                current_session_data['df'] = df
                current_session_data['upload_time'] = timezone.now()

                return redirect('dashboard')

            except Exception as e:
                logging.error(f"Error processing Excel file: {e}")
                form.add_error('file', 'There was an error processing the uploaded Excel file.')

    else:
        form = ExcelFileForm()

    return render(request, 'index.html', {'form': form})


#Cleand the Data line Mobileno and Nominee
def clean_excel_file(df):
    """
    Clean and transform the uploaded DataFrame.
    """
    # Rename column if needed
    if 'Nominee Balance' in df.columns:
        df.rename(columns={'Nominee Balance': 'NBalance'}, inplace=True)

    # Apply formatting utilities
    if 'Nominee' in df.columns:
        df['Nominee'] = df['Nominee'].apply(utils.format_nominee)

    if 'MobileNo' in df.columns:
        df['MobileNo'] = df['MobileNo'].apply(utils.format_mobileno)

    # Create new computed column: TotalDues = PenalInt + IntOnInt
    if 'PenalInt' in df.columns and 'IntOnInt' in df.columns:
        df['TotalDues'] = round(df['PenalInt'] + df['IntOnInt'], 2)
    return df


def clear_session(request):
    """Clear the in-memory data"""
    global current_session_data
    current_session_data = {
        'df': None,
        'upload_time': None
    }
    return redirect('upload_excel_file')
 
##DASHBOARD
def dashboard(request):
    df = current_session_data.get('df')

    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Remove duplicates by MainCode
    unique_clients_df = df.drop_duplicates(subset='MainCode')
    total_clients = len(unique_clients_df)

    # Sum total loan balance
    total_balance = abs(unique_clients_df['Balance'].sum())

    # Filtered categories
    expired_df = df[df['Status'] == 'Expired'].drop_duplicates(subset='MainCode')
    good_df = df[df['Class'] == 'GOOD'].drop_duplicates(subset='MainCode')
    bad_df = df[df['Class'] == 'BAD'].drop_duplicates(subset='MainCode')
    watchlist_df = df[df['Class'] == 'WATCH_LIST'].drop_duplicates(subset='MainCode')
    sub_df = df[df['Class'] == 'SUB'].drop_duplicates(subset='MainCode')
    doubt_df = df[df['Class'] == 'DOUBT'].drop_duplicates(subset='MainCode')

    # Client counts
    expired_clients = len(expired_df)
    good_clients = len(good_df)
    bad_clients = len(bad_df)
    watchlist_clients = len(watchlist_df)
    sub_clients = len(sub_df)
    doubt_clients = len(doubt_df)

    # Loan balances per category
    expired_balance = abs(expired_df['Balance'].sum())
    good_balance = abs(good_df['Balance'].sum())
    bad_balance = abs(bad_df['Balance'].sum())
    watchlist_balance = abs(watchlist_df['Balance'].sum())
    sub_balance = abs(sub_df['Balance'].sum())
    doubt_balance = abs(doubt_df['Balance'].sum())

    # Pie chart: all clients by AcType
    ac_type_counts = unique_clients_df['AcType'].value_counts().to_dict()

    # Doughnut chart: expired by AcType
    expired_by_ac_type = expired_df['AcType'].value_counts().to_dict()

    # Watchlist and Bad clients by AcType
    watchlist_by_ac_type = watchlist_df['AcType'].value_counts().to_dict()
    bad_by_ac_type = bad_df['AcType'].value_counts().to_dict()
    sub_by_ac_type = sub_df['AcType'].value_counts().to_dict()
    doubt_by_ac_type = doubt_df['AcType'].value_counts().to_dict()

    # NPA Calculation
    provisions = {
        'GOOD': 0.01,
        'WATCH_LIST': 0.05,
        'SUB': 0.25,
        'DOUBT': 0.50,
        'BAD': 1.00
    }

    total_outstanding = 0.0
    total_npa = 0.0

    for cls, rate in provisions.items():
        class_df = df[df['Class'] == cls]
        class_balance = abs(class_df['Balance'].sum())
        total_outstanding += class_balance
        total_npa += class_balance * rate

    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding else 0.0 
    npa_balance = round((total_npa / total_outstanding),2)

    context = {
        # Counts
        'total_clients': total_clients,
        'expired_clients': expired_clients,
        'good_clients': good_clients,
        'bad_clients': bad_clients,
        'watchlist_clients': watchlist_clients,
        'sub_clients': sub_clients,
        'doubt_clients': doubt_clients,

        # Balances
        'total_balance': total_balance,
        'expired_balance': expired_balance,
        'good_balance': good_balance,
        'bad_balance': bad_balance,
        'watchlist_balance': watchlist_balance,
        'sub_balance': sub_balance,
        'doubt_balance': doubt_balance,

        # NPA
        'npa_percent': npa_percent,
        'npa_balance': npa_balance,

        # Charts
        'ac_type_counts': ac_type_counts,
        'expired_by_ac_type': expired_by_ac_type,
        'watchlist_by_ac_type': watchlist_by_ac_type,
        'bad_by_ac_type': bad_by_ac_type,
        'substandard_by_ac_type': sub_by_ac_type,
        'doubtful_by_ac_type': doubt_by_ac_type
    }

    return render(request, 'dashboard.html', context)

##Total Clients
def all_clients_view(request):
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')
    
    # Dropdown counts (for all AcTypes)
    ac_type_counts = df['AcType'].value_counts().to_dict()

    # Apply AcType filter if selected
    filtered_df = df.copy()
    if selected_ac_type:
        filtered_df = df[df['AcType'] == selected_ac_type]

    # Drop duplicate MainCode if each client should appear only once
    filtered_clients = filtered_df.drop_duplicates(subset=['MainCode'])

    # Convert to list of dicts for rendering
    client_list = filtered_clients.to_dict(orient='records')

    # Account summary: total accounts per AcType (as list of dicts)
    unique_clients = df.drop_duplicates(subset=['MainCode'])
    account_summary = unique_clients['AcType'].value_counts().reset_index()
    account_summary_list = account_summary.rename(columns={'index': 'AcType', 'AcType': 'TotalAccounts'}).to_dict('records')

    return render(request, 'all_clients.html', {
        'clients': client_list,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_summary': account_summary_list,
        'half': len(account_summary_list) // 2
    })
    
# View: Expired Clients
def expired_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to Expired clients (capital E, lowercase rest)
    expired_df = df[df['Status'] == 'Expired'].copy()

    # All account type counts
    total_counts = df['AcType'].value_counts().to_dict()
    expired_counts = expired_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'expired': expired_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter only ac_types where expired count > 0
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['expired'] > 0
    }

    # Total number of expired clients across all account types
    total_expired_clients = len(expired_df)

    # Optional filtering by account type
    if selected_ac_type:
        expired_df = expired_df[expired_df['AcType'] == selected_ac_type].copy()

    # Convert to list of dictionaries
    expired_clients = expired_df.to_dict(orient='records')

    # Calculate totals
    total_limit = round(expired_df['Limit'].sum(), 2) if len(expired_df) > 0 else 0
    total_balance = round(expired_df['Balance'].sum(), 2) if len(expired_df) > 0 else 0
    total_penal = round(expired_df['PenalInt'].sum(), 2) if len(expired_df) > 0 else 0
    total_int = round(expired_df['NormalInt'].sum(), 2) if len(expired_df) > 0 else 0
    total_intos = round(expired_df['IntOs'].sum(), 2) if len(expired_df) > 0 else 0

    context = {
        'clients': expired_clients,
        'total_limit': total_limit,
        'total_balance': total_balance,
        'total_penal': total_penal,
        'total_int': total_int,
        'total_intos': total_intos,
        'selected_ac_type': selected_ac_type,
        'filtered_account_stats': filtered_account_stats,
        'total_expired_clients': total_expired_clients,
    }

    return render(request, 'expired_clients.html', context)

def ok_clients(request):
    """
    View to display 'GOOD' clients filtered by account type.
    Calculates totals and statistics from the uploaded Excel data.
    """
    df = current_session_data.get('df')

    # Redirect if no data exists
    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Initialize variables
    good_clients = []
    total_intos = 0.0
    total_balance = round(df['Balance'].sum(), 2)
    total_limit = round(df['Limit'].sum(), 2)
    total_int = round(df['NormalInt'].sum(), 2)
    total_penal = round(df['PenalInt'].sum(), 2)
    ac_type_counts = {}
    account_stats = {}
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter GOOD clients
    good_df = df[df['Class'] == 'GOOD']

    # Populate dropdown counts
    ac_type_counts = good_df['AcType'].value_counts().to_dict()

    # Compute overall and GOOD counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    good_counts = good_df['AcType'].value_counts().to_dict()

    # Account statistics (total and good)
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'good': good_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Apply filter if a specific account type is selected
    if selected_ac_type:
        good_df = good_df[good_df['AcType'] == selected_ac_type]

    # Prepare client data and recalculate totals for filtered data
    good_clients = good_df.to_dict(orient='records')
    total_intos = round(good_df['IntOs'].sum(), 2)
    total_balance = round(good_df['Balance'].sum(), 2)
    total_limit = round(good_df['Limit'].sum(), 2)
    total_int = round(good_df['NormalInt'].sum(), 2)
    total_penal = round(good_df['PenalInt'].sum(), 2)

    # Include only account types where GOOD clients exist
    filtered_account_stats = {
        ac_type: stats
        for ac_type, stats in account_stats.items()
        if stats['good'] > 0
    }

    # Render template with context
    return render(request, 'ok_clients.html', {
        'clients': good_clients,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'total_balance': total_balance,
        'total_limit': total_limit,
        'total_int': total_int,
        'total_penal': total_penal
    })
    

# WATCHLIST CLIENTS
def watchlist_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to WATCH_LIST clients
    watchlist_df = df[df['Class'] == 'WATCH_LIST']

    # Count for dropdown
    ac_type_counts = watchlist_df['AcType'].value_counts().to_dict()

    # All account type counts
    total_counts = df['AcType'].value_counts().to_dict()
    watchlist_counts = watchlist_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'watchlist': watchlist_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Optional filtering
    if selected_ac_type:
        watchlist_df = watchlist_df[watchlist_df['AcType'] == selected_ac_type]

    watchlist_clients = watchlist_df.to_dict(orient='records')
    total_intos = round(watchlist_df['IntOs'].sum(), 2)

    # Filter only ac_types where watchlist count > 0
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['watchlist'] > 0
    }

    # ✅ Total number of watchlist clients across all account types
    total_watchlist_clients = sum(watchlist_counts.values())

    return render(request, 'watchlist_clients.html', {
        'clients': watchlist_clients,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'total_watchlist_clients': total_watchlist_clients,  # 🔥 Key addition
    })

    
##BADLIST CLIENTS 
def badlist_clients(request):
    # Get data from session or custom storage
    df = current_session_data.get('df')

    # Handle missing or empty data safely
    if df is None or df.empty:
        messages.error(request, "No data available. Please upload a valid Excel file.")
        return redirect('upload_excel_file')  # change to your upload page URL name

    # Proceed only if df is valid
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter bad clients
    bad_df = df[df['Class'] == 'BAD']

    # Calculating Totals
    total_int, total_intos, total_dues = utils.calculate_totals(bad_df)

    # Account type counts for dropdown
    ac_type_counts = bad_df['AcType'].value_counts().to_dict()

    # Total and bad client counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    bad_counts = bad_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'bad_clients': bad_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter by selected account type if provided
    if selected_ac_type:
        bad_df = bad_df[bad_df['AcType'] == selected_ac_type]
        total_int = round(bad_df['NormalInt'].sum(), 2)
        total_dues = round(bad_df['TotalDues'].sum(), 2)

    # Prepare data for the template
    bad_clients_data = bad_df.to_dict(orient='records')
    total_bad_clients = sum(stats['bad_clients'] for stats in account_stats.values())

    context = {
        'account_stats': account_stats,
        'clients': bad_clients_data,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'total_int': total_int,
        'total_dues': total_dues,
        'total_bad_clients': total_bad_clients
    }

    return render(request, 'badlist_clients.html', context)


    
##DEFAULT CLIENTS
def default_clients(request):
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
        
    default_clients = []
    total_penalint = 0.0
    total_intonint = 0.0
    total_int = 0.0
    ac_type_counts = {}
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter clients with positive PenalInt or IntOnInt
    default_df = df[(df['PenalInt'] > 0) | (df['IntOnInt'] > 0)]
    
    # Remove rows where FirmName starts with a symbol
    default_df = default_df[~default_df['FirmName'].str.match(r'^\W', na=False)]
    
    # Count clients for each AcType category
    ac_type_counts = default_df['AcType'].value_counts().to_dict()
    
    # Format Nominee field and MobileNo
    df['Nominee'] = df['Nominee'].apply(utils.format_nominee)
    df['MobileNo'] = df['MobileNo'].apply(utils.format_mobileno)
    
    # Total Calculation (full dataset)
    total_penalint = round(df['PenalInt'].sum(), 2)
    total_intonint = round(df['IntOnInt'].sum(), 2)
    total_int = round(df['NormalInt'].sum(), 2)
    
    # Apply AcType filter if selected
    if selected_ac_type:
        default_df = default_df[default_df['AcType'] == selected_ac_type]
    
    # Get filtered client records and recalculate totals for filtered set
    default_clients = default_df.to_dict(orient='records')
    total_penalint = round(default_df['PenalInt'].sum(), 2)
    total_intonint = round(default_df['IntOnInt'].sum(), 2)
    total_int = round(default_df['NormalInt'].sum(), 2)

    return render(request, 'default_clients.html', {
        'clients': default_clients,
        'total_penalint': total_penalint,
        'total_intonint': total_intonint,
        'total_int': total_int,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type
    })
   
    
#DOUBT CLIENTS
def doubt_clients(request):
    # Get data from session or custom storage
    df = current_session_data.get('df')  # Ensure current_session_data is defined or injected
    if df is None or df.empty:
        return redirect('upload_excel_file')

    # Ensure 'IntOs' is numeric
    df['IntOs'] = pd.to_numeric(df['IntOs'], errors='coerce').fillna(0)

    # Get selected account type from query parameters
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter doubtful clients
    doubt_df = df[df['Class'] == 'DOUBT']

    # Determine if there are any doubt clients at all
    has_doubt_clients = not doubt_df.empty

    # Account type counts for dropdown
    ac_type_counts = doubt_df['AcType'].value_counts().to_dict()

    # Total and doubt client counts per account type
    total_counts = df['AcType'].value_counts().to_dict()
    doubt_counts = doubt_df['AcType'].value_counts().to_dict()

    # Build account stats dictionary
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'doubt_clients': doubt_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Filter by selected account type if provided
    if selected_ac_type:
        doubt_df = doubt_df[doubt_df['AcType'] == selected_ac_type]

    # Prepare data for the template
    doubt_clients_data = doubt_df.to_dict(orient='records')
    total_intos = round(doubt_df['IntOs'].sum(), 2)

    # Filter account stats with at least one doubt client
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['doubt_clients'] > 0
    }

    return render(request, 'doubt_clients.html', {
        'clients': doubt_clients_data,
        'total_intos': total_intos,
        'ac_type_counts': ac_type_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'has_doubt_clients': has_doubt_clients,
    })


##SUB-STANDARD CLIENTS
def sub_clients(request):
    """Display sub-standard loan clients with optional account type filtering."""

    # Load the session-stored DataFrame
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Safely convert 'IntOs' to numeric and handle missing/invalid values
    df['IntOs'] = pd.to_numeric(df.get('IntOs', 0), errors='coerce').fillna(0)

    # Optional account type filter from the query string
    selected_ac_type = request.GET.get('ac_type', '')

    # Filter records where 'Class' is 'SUB' (sub-standard clients)
    sub_df = df[df['Class'] == 'SUB']

    # Count sub-standard clients by account type
    sub_counts = sub_df['AcType'].value_counts().to_dict()

    # Count total clients by account type from the full dataset
    total_counts = df['AcType'].value_counts().to_dict()

    # Build summary statistics for each account type
    account_stats = {
        ac_type: {
            'total': total_counts.get(ac_type, 0),
            'sub_clients': sub_counts.get(ac_type, 0)
        }
        for ac_type in total_counts
    }

    # Apply account type filter if one is selected
    if selected_ac_type:
        sub_df = sub_df[sub_df['AcType'] == selected_ac_type]

    # Prepare data for the template
    sub_clients_data = sub_df.to_dict(orient='records')
    total_intos = round(sub_df['IntOs'].sum(), 2)

    # Filter out account types with no sub-standard clients for dropdown/menu
    filtered_account_stats = {
        k: v for k, v in account_stats.items() if v['sub_clients'] > 0
    }

    # Boolean flag to determine if sub-standard clients exist at all
    has_sub_clients = any(v['sub_clients'] > 0 for v in account_stats.values())

    # Render template with all required context
    return render(request, 'sub_clients.html', {
        'clients': sub_clients_data,
        'total_intos': total_intos,
        'ac_type_counts': sub_counts,
        'selected_ac_type': selected_ac_type,
        'account_stats': account_stats,
        'filtered_account_stats': filtered_account_stats,
        'has_sub_clients': has_sub_clients,
    })

def calculate_npa(request):
    """
    Calculate Non-Performing Assets (NPA) by classification category.
    
    Args:
        request: Django HttpRequest object
        
    Returns:
        HttpResponse with NPA calculation results
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Classification definitions and their provision percentages
    classifications = ['GOOD', 'WATCH_LIST', 'SUB', 'DOUBT', 'BAD']
    provisions = {
        'GOOD': 0.01, 
        'WATCH_LIST': 0.05, 
        'SUB': 0.25, 
        'DOUBT': 0.50, 
        'BAD': 1.00
    }

    # Initialize data structures
    client_data = {}
    class_summary = {}
    total_outstanding = 0.0
    total_npa = 0.0

    # Calculate NPA for each classification
    for cls in classifications:
        # Filter clients by classification
        class_df = df[df['Class'] == cls]
        
        # Calculate class balance (absolute value)
        total_class_balance = abs(round(class_df['Balance'].sum(), 2))
        total_outstanding += total_class_balance
        
        # Calculate NPA provision for this class
        provision = provisions[cls]
        class_npa = round(total_class_balance * provision, 2)
        total_npa += class_npa

        # Store class summary data
        class_summary[cls] = {
            'balance': total_class_balance,
            'provision': provision,
            'npa': class_npa
        }

        # Store client records for this class
        client_data[cls] = class_df.to_dict(orient='records')

    # Final calculations
    total_npa = round(total_npa, 2)
    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding > 0 else 0.0

    return render(request, 'calculate_npa.html', {
        'client_data': client_data,
        'class_summary': class_summary,
        'total_outstanding': total_outstanding,
        'npa_outstanding': total_npa,
        'npa_percent': npa_percent,
        'total_os': total_outstanding,  # Duplicate of total_outstanding (consider removing)
    })   
    
## SEARCH FUNCTION 
def client_search(request):
    df = current_session_data.get('df')
    
    if df is None or df.empty:
        return redirect('upload_excel_file')
    
    search_query = request.GET.get('q', '').strip()  # Added strip() to remove whitespace
    
    # If search_query is empty, redirect back to the same page (do nothing)
    if not search_query:
        return redirect(request.META.get('HTTP_REFERER', 'client_search'))
    
    # Search both FirmName (case insensitive) and MainCode (exact match)
    results = df[
        df['FirmName'].str.contains(search_query, case=False, na=False) | 
        (df['MainCode'].astype(str) == search_query)
    ]
    # Remove duplicates and sort by FirmName
    results = results.drop_duplicates(subset='MainCode').sort_values('FirmName')
    results_count = len(results)
    
    context = {
        'search_query': search_query,
        'results': results.to_dict('records') if results is not None else None,
        'results_count': results_count,
        'all_clients_count': len(df.drop_duplicates(subset='MainCode'))
    }
    
    return render(request, 'client_search.html', context)

## QUATER BATCH 
def quarter_batch(request):
    batch_int = 0.0
    df = current_session_data.get('df')

    if not isinstance(df, pd.DataFrame) or df.empty:
        return redirect('upload_excel_file')
    
     # Convert AcType to string for consistent comparison
    df['AcType'] = df['AcType'].astype(str).str.strip()
    
    # Filter only AcType 02, 39, and 39.
    valid_ac_types = ['02', '39', '43']
    df = df[df['AcType'].isin(valid_ac_types)]
    
    # Get unique AcTypes from filtered data
    unique_ac_types = df['AcType'].dropna().unique().tolist()

    selected_ac_type = request.GET.get('ac_type', '')  # Get selected AcType from query string
    if selected_ac_type:
        df = df[df['AcType'] == selected_ac_type]

    result_clients = []

    for _, row in df.iterrows():
        if row['Status'] != 'OK':
            continue

        FirmName = row['FirmName']
        MainCode = row['MainCode']
        Nominee = row['Nominee']
        NBalance = row['NBalance']
        IntOs = row['IntOs']
        Limit = row['Limit']
        Balance = abs(row['Balance'])
        
        #Calculate BranchCode
        BranchCode = str(row['MainCode'])[:3]
        
        #Available Limit
        excess_limit = round((Limit - Balance),2) 
        
        if pd.isna([NBalance, IntOs, Limit, Balance]).any():
            continue

        batch_int = 0.0
        batchint_neg = 0.0
            
        if IntOs > NBalance:
            access_int = IntOs - NBalance
            remain_limit = Limit - Balance
            if remain_limit <= 99:
                continue
            elif remain_limit >= access_int:
                batch_int = round(access_int, 2)
                batchint_neg = -1 * batch_int 
            elif remain_limit < access_int:
                batch_int = round(remain_limit, 2)
                batchint_neg = -1 * batch_int        

        result_clients.append({
            'BranchCode': BranchCode,
            'FirmName': FirmName,
            'BatchInt': batch_int,
            'BatchInt_Neg': batchint_neg,
            'MainCode': MainCode,
            'Nominee': Nominee,
            'NBalance': NBalance,
            'Limit': Limit,
            'Balance': Balance,
            'IntOs': IntOs,
            'AcType': row['AcType'],
            'excess_limit': excess_limit
        })

    context = {
        'clients': result_clients,
        'unique_ac_types': unique_ac_types,
        'selected_ac_type': selected_ac_type,
    }
    return render(request, 'quarter_batch.html', context)

#EXPORT QUARTER BATCH
def export_quarter_batch(request):
    df = current_session_data.get('df') 
     # Convert AcType to string for consistent comparison
    df['AcType'] = df['AcType'].astype(str).str.strip()
    
    # Filter only AcType 02, 39, and 39.
    valid_ac_types = ['02', '39', '43']
    df = df[df['AcType'].isin(valid_ac_types)]
    
    # Get unique AcTypes from filtered data
    unique_ac_types = df['AcType'].dropna().unique().tolist()

    selected_ac_type = request.GET.get('ac_type', '')
    if selected_ac_type:
        df = df[df['AcType'] == selected_ac_type]

    export_rows = []

    for _, row in df.iterrows():
        if row['Status'] != 'OK':
            continue

        try:
            NBalance = row['NBalance']
            IntOs = row['IntOs']
            Limit = row['Limit']
            Balance = abs(row['Balance'])
            MainCode = row['MainCode']

            if pd.isna([NBalance, IntOs, Limit, Balance]).any():
                continue

            batch_int = 0
            batchint_neg = 0
            
            if IntOs > NBalance:
                access_int = IntOs - NBalance
                remain_limit = Limit - Balance
                if remain_limit <= 99:
                    continue
                elif remain_limit >= access_int:
                    batch_int = round(access_int, 2)
                    batchint_neg = -1 * batch_int 
                elif remain_limit < access_int:
                    batch_int = round(remain_limit, 2)
                    batchint_neg = -1 * batch_int 
             

                export_rows.append({
                    'BranchCode': str(row['MainCode'])[:3],
                    'MainCode': str(row['MainCode']),
                    'FirmName': row['FirmName'],
                    'Nominee': str(int(float(row['Nominee']))),
                    'BatchInt': batch_int,
                    'BatchInt_Neg': batchint_neg
                })

        except Exception:
            continue

    if not export_rows:
        return HttpResponse("No eligible clients to export.", status=204)

    # Construct Excel table structure to match HTML (forward + reverse rows)
    export_data = []
    for i, row in enumerate(export_rows, start=1):
        # Forward (TranCode 055)
        export_data.append({
            # 'sn': i,
            'BranchCode': row['BranchCode'],
            'MainCode': row['MainCode'],
            'Name': row['FirmName'],
            'TranCode': '055',
            'Amount': row['BatchInt_Neg'],
            'LcyAmount': row['BatchInt_Neg'],
            'Desc1': f"Transfer to {row['Nominee']}",
            'Desc2': "Quarter Interest Payment"
        })

    for i, row in enumerate(export_rows, start=1):
        # Reverse (TranCode 555)
        export_data.append({
            # 'sn': i,
            'BranchCode': row['BranchCode'],
            'MainCode': row['Nominee'],
            'Name': row['FirmName'],
            'TranCode': '555',
            'Amount': row['BatchInt'],
            'LcyAmount': row['BatchInt'],
            'Desc1': f"Transfer from {row['MainCode']}",
            'Desc2': "Quarter Interest Payment"
        })

    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    writer = pd.ExcelWriter(output, engine='xlsxwriter')
    export_df.to_excel(writer, index=False, sheet_name='QuarterBatch')

    # Optional: formatting column width
    worksheet = writer.sheets['QuarterBatch']
    for idx, col in enumerate(export_df.columns):
        worksheet.set_column(idx, idx, 20)

    writer.close()
    output.seek(0)

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=QuarterBatch.xlsx'
    return response 

##EMI Calculation Function
def calculate_emi(principal, rate, tenure):
    """
    Generate full EMI schedule showing principal & interest components monthly.
    """
    monthly_rate = rate / (12 * 100)
    emi = principal * monthly_rate * ((1 + monthly_rate) ** tenure) / (((1 + monthly_rate) ** tenure) - 1)
    balance = principal
    schedule = []

    for month in range(1, tenure + 1):
        interest_payment = balance * monthly_rate
        principal_payment = emi - interest_payment
        balance -= principal_payment
        balance = max(0, balance)  # Prevent negative balance due to rounding

        schedule.append({
            'month': month,
            'emi': round(emi, 2),
            'principal_payment': round(principal_payment, 2),
            'interest_payment': round(interest_payment, 2),
            'remaining_balance': round(balance, 2)
        })

    total_payment = emi * tenure
    total_interest = total_payment - principal

    summary = {
        'emi': round(emi, 2),
        'total_payment': round(total_payment, 2),
        'total_interest': round(total_interest, 2),
        'principal': round(principal, 2),
    }

    return summary, schedule

def emi_view(request):
    emi_data = None
    schedule = None
    if request.method == 'POST':
        form = EMICalculatorForm(request.POST)
        if form.is_valid():
            principal = form.cleaned_data['principal']
            rate = form.cleaned_data['rate']
            tenure = form.cleaned_data['tenure']
            emi_data, schedule = calculate_emi(principal, rate, tenure)
    else:
        form = EMICalculatorForm()

    return render(request, 'emi_form.html', {
        'form': form,
        'emi_data': emi_data,
        'schedule': schedule
    })
         

#Download NPA Report as excel file
def export_npa_report(request):
    """
    Export NPA Classification Report to Excel
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    # Classification definitions and their provision percentages
    classifications = ['GOOD', 'WATCH_LIST', 'SUB', 'DOUBT', 'BAD']
    provisions = {
        'GOOD': 0.01, 
        'WATCH_LIST': 0.05, 
        'SUB': 0.25, 
        'DOUBT': 0.50, 
        'BAD': 1.00
    }

    # Initialize data structures
    export_data = []
    total_outstanding = 0.0
    total_npa = 0.0

    # Calculate NPA for each classification
    for idx, cls in enumerate(classifications, start=1):
        # Filter clients by classification
        class_df = df[df['Class'] == cls]
        
        # Calculate class balance (absolute value)
        total_class_balance = abs(round(class_df['Balance'].sum(), 2))
        total_outstanding += total_class_balance
        
        # Calculate NPA provision for this class
        provision = provisions[cls]
        class_npa = round(total_class_balance * provision, 2)
        total_npa += class_npa

        # Add row to export data
        export_data.append({
            'S.N': idx,
            'Class': cls,
            'Total Loan Outstanding': total_class_balance,
            'Provision Rate': provision,
            'Provisioned Amount': class_npa
        })

    # Add total row
    export_data.append({
        'S.N': '',
        'Class': 'Total',
        'Total Loan Outstanding': round(total_outstanding, 2),
        'Provision Rate': '',
        'Provisioned Amount': round(total_npa, 2)
    })

    # Add NPA percentage row
    npa_percent = round((total_npa / total_outstanding) * 100, 2) if total_outstanding > 0 else 0.0
    export_data.append({
        'S.N': '',
        'Class': 'Total NPA %',
        'Total Loan Outstanding': '',
        'Provision Rate': '',
        'Provisioned Amount': f"{npa_percent}%"
    })

    # Create DataFrame
    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        export_df.to_excel(writer, index=False, sheet_name='NPA Report')
        
        # Get workbook and worksheet objects
        workbook = writer.book
        worksheet = writer.sheets['NPA Report']
        
        # Define formats
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#D6EAF8',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })
        
        total_format = workbook.add_format({
            'bold': True,
            'border': 1,
            'align': 'center'
        })
        
        npa_format = workbook.add_format({
            'bold': True,
            'bg_color': '#D6EAF8',
            'border': 1,
            'align': 'center'
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'center'
        })
        
        # Set column widths
        worksheet.set_column('A:A', 8)   # S.N
        worksheet.set_column('B:B', 20)  # Class
        worksheet.set_column('C:C', 25)  # Total Loan Outstanding
        worksheet.set_column('D:D', 18)  # Provision Rate
        worksheet.set_column('E:E', 22)  # Provisioned Amount
        
        # Apply header format
        for col_num, value in enumerate(export_df.columns.values):
            worksheet.write(0, col_num, value, header_format)
        
        # Apply cell formats to data rows
        for row_num in range(1, len(export_data) - 1):  # Exclude total and NPA% rows
            for col_num in range(len(export_df.columns)):
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], cell_format)
        
        # Apply total row format
        total_row = len(export_data) - 1
        for col_num in range(len(export_df.columns)):
            worksheet.write(total_row, col_num, export_df.iloc[total_row - 1, col_num], total_format)
        
        # Apply NPA% row format
        npa_row = len(export_data)
        for col_num in range(len(export_df.columns)):
            worksheet.write(npa_row, col_num, export_df.iloc[total_row, col_num], npa_format)

    output.seek(0)

    # Create HTTP response
    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=NPA_Classification_Report.xlsx'
    
    return response  

def export_expired_clients(request):
    """
    Export Expired Clients Report to Excel
    """
    # First check if data exists - if not, redirect to upload page
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to Expired clients
    expired_df = df[df['Status'] == 'Expired'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        expired_df = expired_df[expired_df['AcType'] == selected_ac_type].copy()

    # Check if there are any expired clients
    if len(expired_df) == 0:
        return HttpResponse("No expired clients to export.", status=204)

    # Prepare export data
    export_data = []
    for idx, row in expired_df.iterrows():
        export_data.append({
            'S.N': len(export_data) + 1,
            'AcType': row['AcType'],
            'Firm Name': row['FirmName'],
            'Main Code': row['MainCode'],
            'Limit': round(row['Limit'], 2),
            'Balance': round(row['Balance'], 2),
            'Mobile No.': row['MobileNo'],
            'Due Date': row['DueDate'],
            'Total Penal': round(row['PenalInt'], 2),
            'Normal Int': round(row['NormalInt'], 2),
            'IntOs': round(row['IntOs'], 2)
        })

    # Add totals row
    export_data.append({
        'S.N': '',
        'AcType': '',
        'Firm Name': '',
        'Main Code': 'Total',
        'Limit': round(expired_df['Limit'].sum(), 2),
        'Balance': round(expired_df['Balance'].sum(), 2),
        'Mobile No.': '',
        'Due Date': '',
        'Total Penal': round(expired_df['PenalInt'].sum(), 2),
        'Normal Int': round(expired_df['NormalInt'].sum(), 2),
        'IntOs': round(expired_df['IntOs'].sum(), 2)
    })

    # Create DataFrame
    export_df = pd.DataFrame(export_data)

    # Export to Excel in memory
    output = io.BytesIO()
    
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        export_df.to_excel(writer, index=False, sheet_name='Expired Clients')
        
        # Get workbook and worksheet objects
        workbook = writer.book
        worksheet = writer.sheets['Expired Clients']
        
        # Define formats
        header_format = workbook.add_format({
            'bold': True,
            'bg_color': '#F8F9FA',
            'border': 1,
            'align': 'center',
            'valign': 'vcenter'
        })
        
        total_format = workbook.add_format({
            'bold': True,
            'bg_color': '#E9ECEF',
            'border': 1,
            'align': 'center'
        })
        
        cell_format = workbook.add_format({
            'border': 1,
            'align': 'center'
        })
        
        number_format = workbook.add_format({
            'border': 1,
            'align': 'right',
            'num_format': '#,##0.00'
        })
        
        # Set column widths
        worksheet.set_column('A:A', 8)   # S.N
        worksheet.set_column('B:B', 12)  # AcType
        worksheet.set_column('C:C', 30)  # Firm Name
        worksheet.set_column('D:D', 15)  # Main Code
        worksheet.set_column('E:E', 15)  # Limit
        worksheet.set_column('F:F', 15)  # Balance
        worksheet.set_column('G:G', 15)  # Mobile No.
        worksheet.set_column('H:H', 12)  # Due Date
        worksheet.set_column('I:I', 15)  # Total Penal
        worksheet.set_column('J:J', 15)  # Normal Int
        worksheet.set_column('K:K', 15)  # IntOs
        
        # Apply header format
        for col_num, value in enumerate(export_df.columns.values):
            worksheet.write(0, col_num, value, header_format)
        
        # Apply cell formats to data rows (excluding total row)
        for row_num in range(len(export_data) - 1):
            # S.N, AcType, Firm Name, Main Code, Mobile No., Due Date
            for col_num in [0, 1, 2, 3, 6, 7]:
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], cell_format)
            
            # Numeric columns: Limit, Balance, Total Penal, Normal Int, IntOs
            for col_num in [4, 5, 8, 9, 10]:
                worksheet.write(row_num + 1, col_num, export_df.iloc[row_num, col_num], number_format)
        
        # Apply total row format
        total_row_num = len(export_data)
        for col_num in range(len(export_df.columns)):
            if col_num in [4, 5, 8, 9, 10]:  # Numeric columns
                worksheet.write(total_row_num, col_num, export_df.iloc[len(export_data) - 1, col_num], total_format)
            else:
                worksheet.write(total_row_num, col_num, export_df.iloc[len(export_data) - 1, col_num], total_format)

    output.seek(0)

    # Create filename with optional filter info
    filename = 'Expired_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type}'
    filename += '.xlsx'

    # Create HTTP response
    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    
    return response  

#Download Watchlist clients 
def download_watchlist_excel(request):
    """
    Download watchlist clients data as Excel file
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime
    from django.http import HttpResponse
    
    # Get data from session
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to WATCH_LIST clients
    watchlist_df = df[df['Class'] == 'WATCH_LIST'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        watchlist_df = watchlist_df[watchlist_df['AcType'] == selected_ac_type].copy()

    # Check if there are any watchlist clients
    if len(watchlist_df) == 0:
        return HttpResponse("No watchlist clients to export.", status=204)

    # Create a workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Watchlist Clients"

    # Add title row
    ws.merge_cells('A1:K1')
    title_cell = ws['A1']
    title_cell.value = 'Watchlist Clients Report'
    title_cell.font = Font(bold=True, size=14, color="0066CC")
    title_cell.alignment = Alignment(horizontal='center', vertical='center')

    # Add date row
    ws.merge_cells('A2:K2')
    date_cell = ws['A2']
    date_cell.value = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    date_cell.alignment = Alignment(horizontal='center')
    date_cell.font = Font(italic=True, size=10)

    # Add filter info if applicable
    if selected_ac_type:
        ws.merge_cells('A3:K3')
        filter_cell = ws['A3']
        filter_cell.value = f'Account Type: {selected_ac_type}'
        filter_cell.alignment = Alignment(horizontal='center')
        filter_cell.font = Font(bold=True, size=11)
        header_row = 5
    else:
        header_row = 4

    # Define headers
    headers = [
        'SN', 'AcType', 'FirmName', 'MainCode', 'Limit', 
        'Balance', 'Mobile No.', 'DueDate', 'Nominee', 
        'Nominee Balance', 'TotalDues'
    ]

    # Style definitions
    header_fill = PatternFill(start_color="0066CC", end_color="0066CC", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Write headers
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data rows
    total_intos = 0
    data_start_row = header_row + 1

    for idx, (_, row) in enumerate(watchlist_df.iterrows(), 1):
        row_num = data_start_row + idx - 1

        ws.cell(row=row_num, column=1, value=idx)  # SN
        ws.cell(row=row_num, column=2, value=row['AcType'])
        ws.cell(row=row_num, column=3, value=row['FirmName'])
        ws.cell(row=row_num, column=4, value=row['MainCode'])
        ws.cell(row=row_num, column=5, value=round(row['Limit'], 2))
        ws.cell(row=row_num, column=6, value=round(row['Balance'], 2))
        ws.cell(row=row_num, column=7, value=row['MobileNo'])
        ws.cell(row=row_num, column=8, value=str(row['DueDate']) if pd.notna(row['DueDate']) else '')
        ws.cell(row=row_num, column=9, value=row['Nominee'])
        ws.cell(row=row_num, column=10, value=round(row['NBalance'], 2))
        ws.cell(row=row_num, column=11, value=round(row['IntOs'], 2))

        # Apply borders and alignment
        for col_num in range(1, 12):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = border
            if col_num in [5, 6, 10, 11]:  # Numeric columns
                cell.alignment = Alignment(horizontal='right')
            elif col_num == 1:  # SN column
                cell.alignment = Alignment(horizontal='center')

        # Calculate total
        total_intos += float(row['IntOs'] or 0)

    # Add total row
    total_row = data_start_row + len(watchlist_df)
    ws.merge_cells(f'A{total_row}:J{total_row}')
    total_cell = ws.cell(row=total_row, column=1)
    total_cell.value = "Total Amount"
    total_cell.font = Font(bold=True, size=11)
    total_cell.alignment = Alignment(horizontal='center', vertical='center')
    total_cell.border = border
    total_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Apply border to merged cells
    for col in range(2, 11):
        ws.cell(row=total_row, column=col).border = border
        ws.cell(row=total_row, column=col).fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    total_amount_cell = ws.cell(row=total_row, column=11)
    total_amount_cell.value = round(total_intos, 2)
    total_amount_cell.font = Font(bold=True, size=11)
    total_amount_cell.border = border
    total_amount_cell.alignment = Alignment(horizontal='right')
    total_amount_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Adjust column widths
    column_widths = [6, 12, 28, 12, 12, 12, 15, 12, 22, 15, 12]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Freeze header row
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # Prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # Create filename with optional filter info
    filename = 'Watchlist_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type.replace(" ", "_")}'
    filename += f'_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response 


##Download sub-standard file in excel format
def download_sub_clients_excel(request):
    """
    Download sub-standard clients data as Excel file
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime
    from django.http import HttpResponse
    
    # Get data from session
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to SUB clients
    sub_df = df[df['Class'] == 'SUB'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        sub_df = sub_df[sub_df['AcType'] == selected_ac_type].copy()

    # Check if there are any sub-standard clients
    if len(sub_df) == 0:
        return HttpResponse("No sub-standard clients to export.", status=204)

    # Create a workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Sub-standard Clients"

    # Add title row
    ws.merge_cells('A1:K1')
    title_cell = ws['A1']
    title_cell.value = 'Sub-standard Clients Report'
    title_cell.font = Font(bold=True, size=14, color="0066CC")
    title_cell.alignment = Alignment(horizontal='center', vertical='center')

    # Add date row
    ws.merge_cells('A2:K2')
    date_cell = ws['A2']
    date_cell.value = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    date_cell.alignment = Alignment(horizontal='center')
    date_cell.font = Font(italic=True, size=10)

    # Add filter info if applicable
    if selected_ac_type:
        ws.merge_cells('A3:K3')
        filter_cell = ws['A3']
        filter_cell.value = f'Account Type: {selected_ac_type}'
        filter_cell.alignment = Alignment(horizontal='center')
        filter_cell.font = Font(bold=True, size=11)
        header_row = 5
    else:
        header_row = 4

    # Define headers (matching template order)
    headers = [
        'SN', 'AcType', 'Firm Name', 'Main Code', 'Limit', 
        'Balance', 'Mobile No.', 'Due Date', 'Total Dues', 
        'Nominee', 'Nominee Balance'
    ]

    # Style definitions
    header_fill = PatternFill(start_color="0066CC", end_color="0066CC", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Write headers
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data rows
    total_intos = 0
    data_start_row = header_row + 1

    for idx, (_, row) in enumerate(sub_df.iterrows(), 1):
        row_num = data_start_row + idx - 1

        ws.cell(row=row_num, column=1, value=idx)  # SN
        ws.cell(row=row_num, column=2, value=row['AcType'])
        ws.cell(row=row_num, column=3, value=row['FirmName'])
        ws.cell(row=row_num, column=4, value=row['MainCode'])
        ws.cell(row=row_num, column=5, value=round(row['Limit'], 2))
        ws.cell(row=row_num, column=6, value=round(row['Balance'], 2))
        ws.cell(row=row_num, column=7, value=row['MobileNo'])
        ws.cell(row=row_num, column=8, value=str(row['DueDate']) if pd.notna(row['DueDate']) else '')
        ws.cell(row=row_num, column=9, value=round(row['IntOs'], 2))  # Total Dues
        ws.cell(row=row_num, column=10, value=row['Nominee'])
        ws.cell(row=row_num, column=11, value=round(row['NBalance'], 2))

        # Apply borders and alignment
        for col_num in range(1, 12):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = border
            if col_num in [5, 6, 9, 11]:  # Numeric columns
                cell.alignment = Alignment(horizontal='right')
            elif col_num == 1:  # SN column
                cell.alignment = Alignment(horizontal='center')

        # Calculate total
        total_intos += float(row['IntOs'] or 0)

    # Add total row
    total_row = data_start_row + len(sub_df)
    ws.merge_cells(f'A{total_row}:H{total_row}')
    total_cell = ws.cell(row=total_row, column=1)
    total_cell.value = "Total Amount"
    total_cell.font = Font(bold=True, size=11)
    total_cell.alignment = Alignment(horizontal='center', vertical='center')
    total_cell.border = border
    total_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Apply border to merged cells
    for col in range(2, 9):
        ws.cell(row=total_row, column=col).border = border
        ws.cell(row=total_row, column=col).fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    total_amount_cell = ws.cell(row=total_row, column=9)
    total_amount_cell.value = round(total_intos, 2)
    total_amount_cell.font = Font(bold=True, size=11)
    total_amount_cell.border = border
    total_amount_cell.alignment = Alignment(horizontal='right')
    total_amount_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Empty cells after total
    for col in [10, 11]:
        cell = ws.cell(row=total_row, column=col)
        cell.border = border
        cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Adjust column widths
    column_widths = [6, 12, 28, 12, 12, 12, 15, 12, 12, 22, 15]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Freeze header row
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # Prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # Create filename with optional filter info
    filename = 'Sub_Standard_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type.replace(" ", "_")}'
    filename += f'_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response 


def download_bad_excel(request):
    """
    Download BAD status clients data as Excel file
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime
    from django.http import HttpResponse
    import io
    import pandas as pd
    
    # Get data from session
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to BAD clients
    bad_df = df[df['Class'] == 'BAD'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        bad_df = bad_df[bad_df['AcType'] == selected_ac_type].copy()

    # Check if there are any BAD clients
    if len(bad_df) == 0:
        return HttpResponse("No BAD status clients to export.", status=204)

    # Create a workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "BAD Clients"

    # Add title row
    ws.merge_cells('A1:K1')
    title_cell = ws['A1']
    title_cell.value = 'BAD Status Clients Report'
    title_cell.font = Font(bold=True, size=14, color="CC0000")
    title_cell.alignment = Alignment(horizontal='center', vertical='center')

    # Add date row
    ws.merge_cells('A2:K2')
    date_cell = ws['A2']
    date_cell.value = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    date_cell.alignment = Alignment(horizontal='center')
    date_cell.font = Font(italic=True, size=10)

    # Add filter info if applicable
    if selected_ac_type:
        ws.merge_cells('A3:K3')
        filter_cell = ws['A3']
        filter_cell.value = f'Account Type: {selected_ac_type}'
        filter_cell.alignment = Alignment(horizontal='center')
        filter_cell.font = Font(bold=True, size=11)
        header_row = 5
    else:
        header_row = 4

    # Define headers
    headers = [
        'SN', 'AcType', 'FirmName', 'MainCode', 'Limit', 
        'Balance', 'Mobile No.', 'DueDate', 'Nominee', 
        'Nominee Balance', 'TotalDues'
    ]

    # Style definitions
    header_fill = PatternFill(start_color="CC0000", end_color="CC0000", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Write headers
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data rows
    total_intos = 0
    data_start_row = header_row + 1

    for idx, (_, row) in enumerate(bad_df.iterrows(), 1):
        row_num = data_start_row + idx - 1

        ws.cell(row=row_num, column=1, value=idx)  # SN
        ws.cell(row=row_num, column=2, value=row['AcType'])
        ws.cell(row=row_num, column=3, value=row['FirmName'])
        ws.cell(row=row_num, column=4, value=row['MainCode'])
        ws.cell(row=row_num, column=5, value=round(row['Limit'], 2))
        ws.cell(row=row_num, column=6, value=round(row['Balance'], 2))
        ws.cell(row=row_num, column=7, value=row['MobileNo'])
        ws.cell(row=row_num, column=8, value=str(row['DueDate']) if pd.notna(row['DueDate']) else '')
        ws.cell(row=row_num, column=9, value=row['Nominee'])
        ws.cell(row=row_num, column=10, value=round(row['NBalance'], 2))
        ws.cell(row=row_num, column=11, value=round(row['IntOs'], 2))

        # Apply borders and alignment
        for col_num in range(1, 12):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = border
            if col_num in [5, 6, 10, 11]:  # Numeric columns
                cell.alignment = Alignment(horizontal='right')
            elif col_num == 1:  # SN column
                cell.alignment = Alignment(horizontal='center')

        # Calculate total
        total_intos += float(row['IntOs'] or 0)

    # Add total row
    total_row = data_start_row + len(bad_df)
    ws.merge_cells(f'A{total_row}:J{total_row}')
    total_cell = ws.cell(row=total_row, column=1)
    total_cell.value = "Total Amount"
    total_cell.font = Font(bold=True, size=11)
    total_cell.alignment = Alignment(horizontal='center', vertical='center')
    total_cell.border = border
    total_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Apply border to merged cells
    for col in range(2, 11):
        ws.cell(row=total_row, column=col).border = border
        ws.cell(row=total_row, column=col).fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    total_amount_cell = ws.cell(row=total_row, column=11)
    total_amount_cell.value = round(total_intos, 2)
    total_amount_cell.font = Font(bold=True, size=11)
    total_amount_cell.border = border
    total_amount_cell.alignment = Alignment(horizontal='right')
    total_amount_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Adjust column widths
    column_widths = [6, 12, 28, 12, 12, 12, 15, 12, 22, 15, 12]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Freeze header row
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # Prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # Create filename with optional filter info
    filename = 'BAD_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type.replace(" ", "_")}'
    filename += f'_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response


def download_sub_excel(request):
    """
    Download SUB status clients data as Excel file
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime
    from django.http import HttpResponse
    import io
    import pandas as pd
    
    # Get data from session
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to SUB clients
    sub_df = df[df['Class'] == 'SUB'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        sub_df = sub_df[sub_df['AcType'] == selected_ac_type].copy()

    # Check if there are any SUB clients
    if len(sub_df) == 0:
        return HttpResponse("No SUB status clients to export.", status=204)

    # Create a workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "SUB Clients"

    # Add title row
    ws.merge_cells('A1:K1')
    title_cell = ws['A1']
    title_cell.value = 'SUB Status Clients Report'
    title_cell.font = Font(bold=True, size=14, color="FF6600")
    title_cell.alignment = Alignment(horizontal='center', vertical='center')

    # Add date row
    ws.merge_cells('A2:K2')
    date_cell = ws['A2']
    date_cell.value = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    date_cell.alignment = Alignment(horizontal='center')
    date_cell.font = Font(italic=True, size=10)

    # Add filter info if applicable
    if selected_ac_type:
        ws.merge_cells('A3:K3')
        filter_cell = ws['A3']
        filter_cell.value = f'Account Type: {selected_ac_type}'
        filter_cell.alignment = Alignment(horizontal='center')
        filter_cell.font = Font(bold=True, size=11)
        header_row = 5
    else:
        header_row = 4

    # Define headers
    headers = [
        'SN', 'AcType', 'FirmName', 'MainCode', 'Limit', 
        'Balance', 'Mobile No.', 'DueDate', 'Nominee', 
        'Nominee Balance', 'TotalDues'
    ]

    # Style definitions
    header_fill = PatternFill(start_color="FF6600", end_color="FF6600", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Write headers
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data rows
    total_intos = 0
    data_start_row = header_row + 1

    for idx, (_, row) in enumerate(sub_df.iterrows(), 1):
        row_num = data_start_row + idx - 1

        ws.cell(row=row_num, column=1, value=idx)  # SN
        ws.cell(row=row_num, column=2, value=row['AcType'])
        ws.cell(row=row_num, column=3, value=row['FirmName'])
        ws.cell(row=row_num, column=4, value=row['MainCode'])
        ws.cell(row=row_num, column=5, value=round(row['Limit'], 2))
        ws.cell(row=row_num, column=6, value=round(row['Balance'], 2))
        ws.cell(row=row_num, column=7, value=row['MobileNo'])
        ws.cell(row=row_num, column=8, value=str(row['DueDate']) if pd.notna(row['DueDate']) else '')
        ws.cell(row=row_num, column=9, value=row['Nominee'])
        ws.cell(row=row_num, column=10, value=round(row['NBalance'], 2))
        ws.cell(row=row_num, column=11, value=round(row['IntOs'], 2))

        # Apply borders and alignment
        for col_num in range(1, 12):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = border
            if col_num in [5, 6, 10, 11]:  # Numeric columns
                cell.alignment = Alignment(horizontal='right')
            elif col_num == 1:  # SN column
                cell.alignment = Alignment(horizontal='center')

        # Calculate total
        total_intos += float(row['IntOs'] or 0)

    # Add total row
    total_row = data_start_row + len(sub_df)
    ws.merge_cells(f'A{total_row}:J{total_row}')
    total_cell = ws.cell(row=total_row, column=1)
    total_cell.value = "Total Amount"
    total_cell.font = Font(bold=True, size=11)
    total_cell.alignment = Alignment(horizontal='center', vertical='center')
    total_cell.border = border
    total_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Apply border to merged cells
    for col in range(2, 11):
        ws.cell(row=total_row, column=col).border = border
        ws.cell(row=total_row, column=col).fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    total_amount_cell = ws.cell(row=total_row, column=11)
    total_amount_cell.value = round(total_intos, 2)
    total_amount_cell.font = Font(bold=True, size=11)
    total_amount_cell.border = border
    total_amount_cell.alignment = Alignment(horizontal='right')
    total_amount_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Adjust column widths
    column_widths = [6, 12, 28, 12, 12, 12, 15, 12, 22, 15, 12]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Freeze header row
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # Prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # Create filename with optional filter info
    filename = 'SUB_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type.replace(" ", "_")}'
    filename += f'_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response 


def download_doubt_excel(request):
    """
    Download DOUBT status clients data as Excel file
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    from datetime import datetime
    from django.http import HttpResponse
    import io
    import pandas as pd
    
    # Get data from session
    df = current_session_data.get('df')
    if df is None:
        return redirect('upload_excel_file')

    selected_ac_type = request.GET.get('ac_type', '')

    # Filter to DOUBT clients
    doubt_df = df[df['Class'] == 'DOUBT'].copy()

    # Optional filtering by account type
    if selected_ac_type:
        doubt_df = doubt_df[doubt_df['AcType'] == selected_ac_type].copy()

    # Check if there are any DOUBT clients
    if len(doubt_df) == 0:
        return HttpResponse("No DOUBT status clients to export.", status=204)

    # Create a workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "DOUBT Clients"

    # Add title row
    ws.merge_cells('A1:K1')
    title_cell = ws['A1']
    title_cell.value = 'DOUBT Status Clients Report'
    title_cell.font = Font(bold=True, size=14, color="FF9900")
    title_cell.alignment = Alignment(horizontal='center', vertical='center')

    # Add date row
    ws.merge_cells('A2:K2')
    date_cell = ws['A2']
    date_cell.value = f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    date_cell.alignment = Alignment(horizontal='center')
    date_cell.font = Font(italic=True, size=10)

    # Add filter info if applicable
    if selected_ac_type:
        ws.merge_cells('A3:K3')
        filter_cell = ws['A3']
        filter_cell.value = f'Account Type: {selected_ac_type}'
        filter_cell.alignment = Alignment(horizontal='center')
        filter_cell.font = Font(bold=True, size=11)
        header_row = 5
    else:
        header_row = 4

    # Define headers
    headers = [
        'SN', 'AcType', 'FirmName', 'MainCode', 'Limit', 
        'Balance', 'Mobile No.', 'DueDate', 'Nominee', 
        'Nominee Balance', 'TotalDues'
    ]

    # Style definitions
    header_fill = PatternFill(start_color="FF9900", end_color="FF9900", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Write headers
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_num)
        cell.value = header
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    # Write data rows
    total_intos = 0
    data_start_row = header_row + 1

    for idx, (_, row) in enumerate(doubt_df.iterrows(), 1):
        row_num = data_start_row + idx - 1

        ws.cell(row=row_num, column=1, value=idx)  # SN
        ws.cell(row=row_num, column=2, value=row['AcType'])
        ws.cell(row=row_num, column=3, value=row['FirmName'])
        ws.cell(row=row_num, column=4, value=row['MainCode'])
        ws.cell(row=row_num, column=5, value=round(row['Limit'], 2))
        ws.cell(row=row_num, column=6, value=round(row['Balance'], 2))
        ws.cell(row=row_num, column=7, value=row['MobileNo'])
        ws.cell(row=row_num, column=8, value=str(row['DueDate']) if pd.notna(row['DueDate']) else '')
        ws.cell(row=row_num, column=9, value=row['Nominee'])
        ws.cell(row=row_num, column=10, value=round(row['NBalance'], 2))
        ws.cell(row=row_num, column=11, value=round(row['IntOs'], 2))

        # Apply borders and alignment
        for col_num in range(1, 12):
            cell = ws.cell(row=row_num, column=col_num)
            cell.border = border
            if col_num in [5, 6, 10, 11]:  # Numeric columns
                cell.alignment = Alignment(horizontal='right')
            elif col_num == 1:  # SN column
                cell.alignment = Alignment(horizontal='center')

        # Calculate total
        total_intos += float(row['IntOs'] or 0)

    # Add total row
    total_row = data_start_row + len(doubt_df)
    ws.merge_cells(f'A{total_row}:J{total_row}')
    total_cell = ws.cell(row=total_row, column=1)
    total_cell.value = "Total Amount"
    total_cell.font = Font(bold=True, size=11)
    total_cell.alignment = Alignment(horizontal='center', vertical='center')
    total_cell.border = border
    total_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Apply border to merged cells
    for col in range(2, 11):
        ws.cell(row=total_row, column=col).border = border
        ws.cell(row=total_row, column=col).fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    total_amount_cell = ws.cell(row=total_row, column=11)
    total_amount_cell.value = round(total_intos, 2)
    total_amount_cell.font = Font(bold=True, size=11)
    total_amount_cell.border = border
    total_amount_cell.alignment = Alignment(horizontal='right')
    total_amount_cell.fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")

    # Adjust column widths
    column_widths = [6, 12, 28, 12, 12, 12, 15, 12, 22, 15, 12]
    for i, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Freeze header row
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)

    # Prepare response
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    # Create filename with optional filter info
    filename = 'DOUBT_Clients_Report'
    if selected_ac_type:
        filename += f'_{selected_ac_type.replace(" ", "_")}'
    filename += f'_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'

    response = HttpResponse(
        output,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response







