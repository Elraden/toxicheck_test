"""Study-facing projection: exactly one accepted analysis per method.

Technical rows are retained in the existing research tables, never exported as observations.
The order of attempts is the server order (started_at, id).
"""
def final_attempt(run, method):
    if method == 'ocr':
        attempts, selected = run.get('attempts', []), run.get('selected_attempt_id')
    else:
        attempts, selected = run.get('barcode_attempts', []), run.get('selected_barcode_attempt_id')
    if selected is not None:
        return next((a for a in attempts if a['id']==selected), None)
    return attempts[-1] if attempts else None


# SQL equivalents for admin list filters and photo access; only fixed aliases/columns.
FINAL_OCR = """SELECT a.id FROM research.attempts a WHERE a.run_id=r.id
 ORDER BY (a.id=r.selected_attempt_id) DESC NULLS LAST,a.started_at DESC,a.id DESC LIMIT 1"""
FINAL_BARCODE = """SELECT b.id FROM research.barcode_attempts b WHERE b.run_id=r.id
 ORDER BY (b.id=r.selected_barcode_attempt_id) DESC NULLS LAST,b.started_at DESC,b.id DESC LIMIT 1"""
FINAL_PHOTO = ("COALESCE((SELECT photo_id FROM research.attempts WHERE id=(" + FINAL_OCR + ")),(SELECT p.id FROM research.photos p WHERE p.run_id=r.id ORDER BY p.uploaded_at DESC,p.id DESC LIMIT 1))")


def final_projection(run):
    result = dict(run)
    ocr = final_attempt(run, 'ocr')
    barcode = final_attempt(run, 'barcode')
    def clean(item):
        return {k:v for k,v in item.items() if k != 'retry_of_run_id'}
    result['attempts'] = [clean(ocr)] if ocr else []
    # Historical OCR storage uses app_e2e_ms for both success and failure.
    # In the study projection never label a failure response as successful App E2E.
    if ocr and ocr.get('status')!='success':
        item=result['attempts'][0]
        if 'failure_response_ms' not in item:
            item['failure_response_ms']=item.get('app_e2e_ms')
        item['app_e2e_ms']=None
    result['barcode_attempts'] = [clean(barcode)] if barcode else []
    photos = run.get('photos', [])
    # Retain evidence even when OCR never produced an attempt.
    photo_id = ocr.get('photo_id') if ocr else photos[-1]['id'] if photos else None
    result['photos'] = [p for p in photos if p['id']==photo_id]
    stage_events = {'start_manual','finish_manual','save_external_search','start_app','finish_app',
                    'start_barcode','finish_barcode','annotate','abort','skip_manual','skip_app','skip_barcode',
                    'validation_updated','case_linked'}
    result['audit'] = [a for a in run.get('audit', []) if a.get('event') in stage_events]
    return result
