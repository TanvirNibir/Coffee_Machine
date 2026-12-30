"""Sales reports, on screen and as files."""
from flask import Response, request

from app.api import api_bp
from app.api.access import login_required
from app.api.responses import ok
from app.api.validation import BadInput, report_period
from app.documents.sales_report import sales_csv, sales_pdf
from app.models import ShopConfig
from app.services import ReportService

FORMATS = {'csv': (sales_csv, 'text/csv'), 'pdf': (sales_pdf, 'application/pdf')}


@api_bp.route('/reports/summary', methods=['GET'])
@login_required(manager=True)
def get_summary():
    return ok(ReportService.summary(*report_period()))


@api_bp.route('/reports/export', methods=['GET'])
@login_required(manager=True)
def export_report():
    extension = request.args.get('format', 'csv').lower()
    if extension not in FORMATS:
        raise BadInput('Format must be csv or pdf')
    build, mimetype = FORMATS[extension]
    report = ReportService.summary(*report_period())
    name = f'sales_{report["start"]}_{report["end"]}.{extension}'
    return Response(build(report, ShopConfig.get_config()), mimetype=mimetype,
                    headers={'Content-Disposition': f'attachment; filename={name}'})
