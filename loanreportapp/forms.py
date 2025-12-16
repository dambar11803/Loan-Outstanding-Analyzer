from django import forms 

class ExcelFileForm(forms.Form):
    file = forms.FileField(
        label='Select Excel file',
        widget=forms.FileInput(attrs={'accept': '.xlsx,.xls'})
    )

    
class EMICalculatorForm(forms.Form):
    principal = forms.FloatField(label='Principal Amount (Rs.)', min_value=1)
    rate = forms.FloatField(label='Annual Interest Rate (%)', min_value=0.1)
    tenure = forms.IntegerField(label='Tenure (in months)', min_value=1)    