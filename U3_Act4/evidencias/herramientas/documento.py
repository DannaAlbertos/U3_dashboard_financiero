"""Completa una copia del Word original sin reconstruir estilos ni portada."""
from pathlib import Path
import re
from copy import deepcopy
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph

ROOT = Path(__file__).resolve().parents[3]
ACT = ROOT/'U3_Act4'
OUT = ACT/'evidencias'
FILES = ['g00_pytest_passed', 'g01_banco_control', 'g02_caja_en_rojo',
         'g03_ahorro_sin_movimientos', 'g04_empresa_control',
         'g05_cambio_periodo_noviembre', 'g06_comparacion_cuentas_vs_general',
         'g07_rol_consulta_graficas', 'g08_sin_token_rechazado',
         'g09_aislamiento_otra_empresa', 'g10_nuevo_movimiento_actualiza_grafica']
CAPTIONS = [
    'G00: La suite de gráficas aprobó las 13 pruebas.',
    'G01: Banco cierra el período con $1,800.00 MXN.',
    'G02: Caja cierra en -$200.00 MXN y aparece marcada en rojo.',
    'G03: Ahorro muestra cinco días sin movimientos y saldo cero.',
    'G04: La empresa cierra en $1,600.00 MXN, igual al balance general.',
    'G05: Noviembre muestra 30 días y Banco Principal cierra en $27,625.25.',
    'G06: Los cierres por cuenta suman $48,276.20 MXN, con una cuenta en rojo.',
    'G07: CONSULTA visualiza las gráficas y tiene restringida la escritura.',
    'G08: Las consultas sin token o con token inválido se rechazan.',
    'G09: Una cuenta ajena y una inexistente reciben el mismo rechazo.',
    'G10: El ingreso de $200.00 eleva el saldo de Banco a $2,000.00 MXN.',
]

def insert_after(anchor):
    el=OxmlElement('w:p');anchor._p.addnext(el)
    return Paragraph(el,anchor._parent)

def caption(p,text):
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before=Pt(3)
    p.paragraph_format.space_after=Pt(4)
    p.paragraph_format.keep_with_next=False
    r=p.add_run(text);r.font.name='Calibri';r.font.size=Pt(8)
    r.font.color.rgb=RGBColor.from_string('475569')

def main():
    doc=Document(ACT/'U3_Actividad4_Evidencias.docx')
    original=list(doc.paragraphs)
    # Eliminar solo los saltos vacíos; cada caso con su captura ocupa su página.
    for p in original:
        if not p.text and p._p.xpath('.//w:br[@w:type="page"]'):
            p._p.getparent().remove(p._p)
    original[18].paragraph_format.page_break_before=True
    # Las credenciales incluidas en el original no se reproducen en los entregables.
    for p in original:
        if p.text.startswith('Contexto: Usuario: consulta.demo4'):
            for r in p.runs:r.text=re.sub(r'\s*/\s*[^|]+(?=\|)', '', r.text)
    for p in original:
        if p.text.startswith('Contexto: GraphiQL'):
            for r in p.runs:r.text=r.text.replace('GraphiQL','Consola auxiliar HTTP GraphQL')
    for r in original[34].runs:
        r.text=r.text.replace('la línea termina en -200.00 MXN y se marca en rojo.',
                              'el saldo termina en -200.00 MXN, con indicador y barra comparativa en rojo.')
    headings=[i for i,p in enumerate(original) if re.match(r'^G\d\d —',p.text)]
    width=doc.sections[0].page_width-doc.sections[0].left_margin-doc.sections[0].right_margin
    for n,start in enumerate(headings):
        original[start].paragraph_format.page_break_before=True
        end=next(i for i in range(start+1,len(original)) if original[i].text.startswith('Resultado esperado:'))
        result=original[end]
        result.paragraph_format.keep_with_next=True
        pic=insert_after(result)
        pic.alignment=WD_ALIGN_PARAGRAPH.CENTER
        pic.paragraph_format.space_before=Pt(5)
        pic.paragraph_format.space_after=Pt(0)
        pic.paragraph_format.keep_with_next=True
        pic.add_run().add_picture(str(OUT/(FILES[n]+'.png')),width=width)
        caption(insert_after(pic),CAPTIONS[n])
    # Evidencias HTTP complementarias conservadas junto a la matriz original.
    for title,file,desc in [
        ('G07 — Comprobación complementaria de permisos','g07_consulta_escritura_rechazada.png','El backend rechaza createTransaction para el rol CONSULTA.'),
        ('G10 — Registro del movimiento en la API','g10_mutacion_real.png','La API confirma el ingreso de $200.00 MXN en la base temporal.')]:
        p=doc.add_paragraph();p.paragraph_format.page_break_before=True
        r=p.add_run(title);r.bold=True;r.font.name='Calibri';r.font.size=Pt(13);r.font.color.rgb=RGBColor.from_string('1B244B')
        p=doc.add_paragraph();p.add_run().add_picture(str(OUT/file),width=width)
        caption(doc.add_paragraph(),desc)
    p=doc.add_paragraph('Verificación de la entrega')
    p.paragraph_format.page_break_before=True
    p.runs[0].bold=True
    for text in [
        'Repositorio: https://github.com/DannaAlbertos/U3_dashboard_financiero · rama main · commit 803386a.',
        'Backend: U3_Act4. Frontend: dashboard.html. Ejecución con SQLite temporal fuera del repositorio.',
        'Pruebas de gráficas: 13 aprobadas. Suite completa U3_Act4: 169 aprobadas. Prueba de frontend Node: 1 aprobada.',
        'Los registros completos y las comprobaciones de Playwright están en U3_Act4/evidencias/.',
        'Las advertencias de las pruebas corresponden al uso de datetime.utcnow() deprecado; no hubo pruebas fallidas.',
        'G08 y G09 se capturaron con una consola auxiliar de peticiones HTTP reales a /graphql; los tokens permanecen ocultos.',
        'En G02 el saldo negativo está identificado en rojo en el indicador y en la gráfica comparativa; la línea acumulada conserva el color negro del frontend.',
        'El PDF técnico de referencia contiene una mención a 12 pruebas en su conclusión; la ejecución real confirma 13.',
        'Video: demostracion_dashboard.mp4. Los documentos y las bases originales se conservan sin cambios.',
    ]:
        p=doc.add_paragraph(text)
        for r in p.runs:r.font.name='Calibri';r.font.size=Pt(10)
    dest=OUT/'U3_Actividad4_Evidencias_Completo.docx'
    doc.save(dest)
    print(dest)

if __name__=='__main__':main()
