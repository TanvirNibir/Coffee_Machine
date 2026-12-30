"""The sales report as a CSV or PDF file."""
import csv
import io
from typing import Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import ShopConfig


def _report_rows(report: Dict, shop: ShopConfig) -> List:
    rows = [
        ('Orders', str(report['orders'])),
        ('Sales', f'{report["gross"]:.2f}'),
        ('Discounts, already taken off sales', f'{report["discounts"]:.2f}'),
        (f'Refunds ({report["refund_count"]})', f'{-report["refunds"] or 0:.2f}'),
        ('Takings', f'{report["takings"]:.2f}'),
        (f'{shop.tax_label} included in takings', f'{report["tax"]:.2f}'),
    ]
    return rows + [(f'{method.capitalize()} takings', f'{amount:.2f}')
                   for method, amount in sorted(report['by_method'].items())]


def _revenue_heading(shop: ShopConfig) -> str:
    return 'Revenue' if shop.prices_include_tax else f'Revenue before {shop.tax_label}'


def _csv_cell(value: str) -> str:
    """Stop spreadsheets from running a name such as `=cmd()` as a formula."""
    return "'" + value if value[:1] in '=+-@' else value


def sales_csv(report: Dict, shop: ShopConfig) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_csv_cell(shop.shop_name)])
    writer.writerow(['From', report['start'], 'To', report['end']])
    writer.writerow(['Currency', shop.currency_symbol])
    writer.writerow([])
    writer.writerows(_report_rows(report, shop))
    writer.writerow([])
    writer.writerow(['Item', 'Category', 'Quantity', _revenue_heading(shop)])
    for item in report['by_item']:
        writer.writerow([_csv_cell(item['name'].capitalize()), _csv_cell(item['category']), item['quantity'],
                         f'{item["revenue"]:.2f}'])
    # The BOM makes Excel read € and accents correctly
    return '\ufeff' + out.getvalue()


def sales_pdf(report: Dict, shop: ShopConfig) -> bytes:
    brand, rule = colors.HexColor(shop.primary_color), colors.HexColor('#D5DDE8')
    styles = getSampleStyleSheet()
    title = ParagraphStyle('ShopTitle', parent=styles['Title'], alignment=0, textColor=brand, spaceAfter=2 * mm)

    def table(rows, widths, header=False):
        style = [('ALIGN', (1, 0), (-1, -1), 'RIGHT'), ('LINEBELOW', (0, 0), (-1, -1), 0.5, rule),
                 ('FONTSIZE', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]
        if header:
            style += [('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (-1, 0), brand)]
        return Table(rows, colWidths=widths, style=TableStyle(style), hAlign='LEFT', repeatRows=int(header))

    def plain(value: str) -> str:
        return value.replace('&', '&amp;').replace('<', '&lt;')

    period = report['start'] if report['start'] == report['end'] else f'{report["start"]} to {report["end"]}'
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, title='Sales report').build([
        Paragraph(plain(shop.shop_name), title),
        Paragraph(f'Sales report, {period}. Amounts in {plain(shop.currency_symbol)}', styles['Normal']),
        Spacer(1, 6 * mm),
        table(_report_rows(report, shop), [90 * mm, 40 * mm]),
        Spacer(1, 8 * mm),
        table([['Item', 'Quantity', _revenue_heading(shop)]] + [
            [item['name'].capitalize(), str(item['quantity']), f'{item["revenue"]:.2f}'] for item in report['by_item']
        ], [80 * mm, 30 * mm, 60 * mm], header=True),
    ])
    return buffer.getvalue()
