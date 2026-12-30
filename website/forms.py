from django import forms

SERVICE_CHOICES = [
    ('', '— Select a service —'),
    ('Junk Removal', 'Junk Removal'),
    ('Move In/Move Out Cleaning', 'Move In/Move Out Cleaning'),
    ('Demolition', 'Demolition'),
    ('Fence Removal', 'Fence Removal'),
    ('Estate Clean-Out', 'Estate Clean-Out'),
    ('Eviction Clean-Out', 'Eviction Clean-Out'),
    ('Foreclosure Clean-Out', 'Foreclosure Clean-Out'),
    ('Bulk Cardboard Removal & Pickup', 'Bulk Cardboard Removal & Pickup'),
    ('Garage Clean-Out', 'Garage Clean-Out'),
    ('Storage Unit Clean-Out', 'Storage Unit Clean-Out'),
    ('Hot Tub Removal', 'Hot Tub Removal'),
    ('Scrap Metal Removal', 'Scrap Metal Removal'),
    ('Biohazard Cleanup', 'Biohazard & Animal Waste Cleanup'),
    ('Estate & Hoarder Cleanout', 'Estate & Hoarder Cleanout'),
    ('Property Manager Services', 'Property Manager Services'),
    ('Other', 'Other'),
]

TIME_CHOICES = [
    ('', '— Preferred time —'),
    ('Morning (6:30am–12pm)', 'Morning (6:30am–12pm)'),
    ('Afternoon (12pm–4:30pm)', 'Afternoon (12pm–4:30pm)'),
    ('Anytime', 'Anytime'),
]


# Start of each window, as OmniHQ needs a real time (it ignores the label text).
TIME_WINDOW_START = {
    'Morning (6:30am–12pm)': '06:30',
    'Afternoon (12pm–4:30pm)': '12:00',
}


class ServiceField(forms.ChoiceField):
    """A service name we don't recognise is still a lead, so file it under Other."""

    def to_python(self, value):
        value = super().to_python(value)
        return value if not value or self.valid_value(value) else 'Other'


class QuoteForm(forms.Form):
    first_name = forms.CharField(max_length=100, label='First Name')
    last_name = forms.CharField(max_length=100, label='Last Name')
    email = forms.EmailField(label='Email Address')
    phone = forms.CharField(max_length=20, label='Phone Number')
    service_type = ServiceField(choices=SERVICE_CHOICES, label='Service Needed')
    address = forms.CharField(max_length=255, label='Property Address', required=False)
    city = forms.CharField(max_length=100, label='City', required=False)
    state = forms.CharField(max_length=50, label='State', required=False, initial='TN')
    zip_code = forms.CharField(max_length=10, label='Zip Code', required=False)
    description = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 4}),
        label='Describe what you need removed or cleaned',
        required=False,
    )
    photo = forms.FileField(
        required=False,
        label='Upload a photo (optional)',
        widget=forms.FileInput(attrs={'accept': 'image/*'}),
    )


class BookingForm(forms.Form):
    first_name = forms.CharField(max_length=100, label='First Name')
    last_name = forms.CharField(max_length=100, label='Last Name')
    email = forms.EmailField(label='Email Address')
    phone = forms.CharField(max_length=20, label='Phone Number')
    service_type = ServiceField(choices=SERVICE_CHOICES, label='Service Needed')
    address = forms.CharField(max_length=255, label='Property Address')
    city = forms.CharField(max_length=100, label='City')
    state = forms.CharField(max_length=50, label='State', initial='TN')
    zip_code = forms.CharField(max_length=10, label='Zip Code')
    preferred_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date'}),
        label='Preferred Date',
        required=False,
    )
    preferred_time = forms.ChoiceField(choices=TIME_CHOICES, label='Preferred Time Window', required=False)
    notes = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        label='Additional Notes',
        required=False,
    )
