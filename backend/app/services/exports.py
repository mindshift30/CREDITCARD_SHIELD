def spreadsheet_cell(value):
    # CSV quoting alone does not prevent spreadsheet formula interpretation.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value
