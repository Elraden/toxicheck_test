"""Lossless JSON plus flat CSV/XLSX sheets, with spreadsheet formula protection."""
import csv
import json
import re
from io import StringIO, BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from app.services.research_storage import photo_path
from app.services.research_final import final_projection, final_attempt
from app.services.research_validation import canonical_code, canonical_set, personal_truth, validation_source


def cell(value):
    if value is None:
        return ''
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    elif not isinstance(value, (str, int, float, bool)):
        value = str(value)
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
        value = "'" + value
    return value


def elapsed_ms(start,end):
    if start is None or end is None:
        return None
    from datetime import datetime
    if isinstance(start,str): start=datetime.fromisoformat(start)
    if isinstance(end,str): end=datetime.fromisoformat(end)
    return max(0,round((end-start).total_seconds()*1000))


def protocol_rows(run):
    """One final record per started or explicitly skipped method; one E-pair per method."""
    identity={k:run.get(k) for k in ('participant_id','participant_number','study_id','case_id','protocol_version')}
    identity['research_run_id']=run['id']
    codes=list(dict.fromkeys(item['e_code'] for item in run.get('exclusions',[])))
    validation=run.get('validation') or {}
    truth=personal_truth(codes, validation)
    source=validation_source(validation)
    # Full legacy lists remain lossless in the validation record, not the personal check projection.
    ground_truth=(validation.get('ground_truth_e_codes') if run.get('scenario')=='ocr_quality'
                  else [code for code in codes if truth[code] is True])
    projected=final_projection(run)
    photo_id=projected['photos'][0]['id'] if projected['photos'] else None
    checks,pairs=[],[]
    for method,prefix in (('manual','manual'),('ocr','app'),('barcode','barcode')):
        started,finished=run.get(prefix+'_started_at'),run.get(prefix+'_finished_at')
        skipped=run.get(prefix+'_skipped',False)
        a=final_attempt(run,method) if method!='manual' else None
        if started is None and not a and not skipped: continue
        a=a or {}
        result=a.get('result') or {}
        analysis=result.get('analysis') or {}
        attempt_status=a.get('status')
        aborted=run.get('stage')=='aborted' and run.get('aborted_stage')==prefix+'_active'
        delivered=attempt_status=='success' and bool(analysis) and a.get('displayed_at') is not None
        success=finished is not None and not aborted and not skipped and (method=='manual' or delivered)
        # A voluntarily stopped scan is not a technical failure.
        interrupted=aborted or (finished is not None and attempt_status=='interrupted')
        status=('skipped' if skipped else 'interrupted' if interrupted else 'success' if success
                else {'product_not_found':'no_data','composition_missing':'insufficient_data'}.get(attempt_status,'failed') if finished is not None
                else 'incomplete')
        technical_failure=finished is not None and not skipped and not aborted and not success and attempt_status in (
            'needs_retake','error','service_error','network_error','timeout','camera_error','no_code')
        data_unavailable=finished is not None and not aborted and attempt_status in ('product_not_found','composition_missing')
        raw_detected=result.get('app_detected_e_codes')
        if raw_detected is None and analysis:
            raw_detected=sorted({m['code'].upper() for m in analysis.get('matched',[]) if m.get('code')})
        canonical_detected=canonical_set(raw_detected or [])
        detected={code for code in codes if canonical_code(code) in canonical_detected} if delivered else set()
        found=a.get('product_found')
        available=a.get('ingredients_available')
        if method=='barcode' and found is None: found=result.get('productFound')
        if method=='barcode' and available is None and found: available=bool((result.get('ingredientsText') or '').strip())
        e2e=a.get('app_e2e_ms')
        checks.append({**identity,'record_type':'task','run_id':run['id'],'method':method,
            'task_started_at':started,'task_finished_at':finished,'task_duration_ms':run.get(prefix+'_duration_ms'),
            'status':status,'selected_e_codes':codes,'user_answers':run.get('manual_answers') if method=='manual' else None,
            'external_search_used':run.get('external_search_used') if method=='manual' else None,
            'input_method':a.get('capture_source') if method=='ocr' else 'barcode' if method=='barcode' else 'manual',
            'analysis_started_at':a.get('started_at') if method=='ocr' else a.get('detected_at'),
            'result_displayed_at':a.get('displayed_at'),'app_e2e_ms':e2e if success else None,
            'failure_response_ms':(a.get('failure_response_ms',e2e) if method=='ocr' else a.get('failure_response_ms')) if not delivered else None,
            'barcode_decoded_at':a.get('detected_at'),'detection_ms':a.get('client_detection_ms'),
            'lookup_ms':a.get('lookup_ms'),'server_processing_ms':a.get('server_processing_ms'),
            'product_found':found,'ingredients_available':available,'ingredients_sufficient':a.get('ingredients_sufficient'),
            'analysis_success':delivered if method!='manual' and a else None,'successful_check':success if finished is not None else None,
            'fallback_used':False,'failure_kind':'technical' if technical_failure else 'unavailable_data' if data_unavailable else 'permission' if attempt_status=='camera_denied' and not aborted else None,
            'error_reason':run.get('error_reason') if aborted else a.get('error') or (attempt_status if technical_failure or data_unavailable else None),
            'raw_ingredient_text':result.get('raw_ingredient_text') if method=='ocr' else result.get('ingredientsText'),
            'normalized_ingredients':analysis.get('tokens'),'app_detected_e_codes':raw_detected if delivered else None,
            'matched_restrictions':sorted(detected) if delivered else None,'photo_id':photo_id,
            'app_version':a.get('app_version'),'pipeline_version':a.get('pipeline_version'),'catalog_version':a.get('catalog_version'),
            'verified_label_text':validation.get('verified_label_text'),'ground_truth_e_codes':ground_truth,
            'validation_status':validation.get('status'),'validation_source':source})
        if method=='manual': continue
        for code in codes:
            actual=truth[code]
            pair_confirmed=actual is not None
            predicted=code in detected if success else None
            outcome=None
            if pair_confirmed and success:
                outcome=('TP' if predicted else 'FN') if actual else ('FP' if predicted else 'TN')
            elif pair_confirmed and technical_failure and actual:
                outcome='FN'
                predicted=False
            pairs.append({**identity,'run_id':run['id'],'method':method,'e_code':code,
                'ground_truth_present':actual,'detected':predicted,'classification':outcome,
                'validation_status':validation.get('status'),'validation_source':source,
                'personal_e_answer':(validation.get('personal_e_answers') or {}).get(code),
                'completed_check':success,
                'include_primary':pair_confirmed and success,
                'include_supplementary':pair_confirmed and (success or (technical_failure and actual))})
    case={**identity,'case_title':run.get('case_title'),'selected_e_codes':codes,
        'photo_ids':[p.get('id') for p in projected['photos']],
        'verified_label_text':validation.get('verified_label_text'),'ground_truth_e_codes':ground_truth,
        'validation_status':validation.get('status'),'validation_source':source,'user_label_text':run.get('user_label_text')}
    return checks,pairs,case


def sheets(details):
    output = {key: [] for key in ('runs', 'answers', 'attempts', 'photos', 'validations', 'audit', 'barcode_attempts', 'satisfaction', 'checks', 'e_detections', 'cases')}
    rated = set()
    for raw in details:
        run=final_projection(raw)
        checks,pairs,case=protocol_rows(run)
        output['checks'].extend(checks)
        output['e_detections'].extend(pairs)
        output['cases'].append(case)
        output['runs'].append({k: v for k, v in run.items() if k not in ('photos', 'attempts', 'audit', 'validation', 'manual_answers', 'app_answers', 'barcode_attempts', 'satisfaction')})
        for method in ('manual', 'app'):
            for code, answer in run.get(f'{method}_answers', {}).items():
                output['answers'].append({'run_id': run['id'], 'method': method, 'e_code': code, 'answer': answer})
        for kind in ('attempts', 'photos', 'audit'):
            output[kind].extend({'run_id': run['id'], **item} for item in run[kind])
        output['barcode_attempts'].extend({'run_id':run['id'],'participant_id':run.get('participant_id'),
            'participant_number':run.get('participant_number'),**item} for item in run.get('barcode_attempts',[]))
        rating=run.get('satisfaction')
        if rating and rating['participant_id'] not in rated:
            rated.add(rating['participant_id'])
            output['satisfaction'].append({'participant_number':run.get('participant_number'),'csi_score':rating['score'],**rating})
        if run['validation']:
            output['validations'].append({**run['validation'], 'validation_source': validation_source(run['validation'])})
    return output


def write_export(target: Path, details: list, photos: list, include_photos: bool, excel: bool):
    details = [final_projection(run) for run in details]
    final_photo_ids = {p['id'] for run in details for p in run['photos']}
    photos = [p for p in photos if p['id'] in final_photo_ids]
    with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
        raw=json.dumps(details, ensure_ascii=False, default=str, indent=2)
        archive.writestr('data.json', raw)
        archive.writestr('experiment.json', raw)
        tables = sheets(details)
        workbook = None
        if excel:
            from openpyxl import Workbook
            workbook = Workbook(write_only=True)
        for name, rows in tables.items():
            columns = list(dict.fromkeys(key for row in rows for key in row)) or ['run_id']
            stream = StringIO(newline='')
            writer = csv.writer(stream)
            writer.writerow(columns)
            sheet = workbook.create_sheet(name) if workbook else None
            if sheet is not None:
                sheet.append(columns)
            for row in rows:
                values = [cell(row.get(key)) for key in columns]
                writer.writerow(values)
                if sheet is not None:
                    # Excel limits cell text; full values remain in CSV/data.json.
                    sheet.append([re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', value)[:32767]
                                  if isinstance(value, str) else value for value in values])
            archive.writestr(f'{name}.csv', '\ufeff' + stream.getvalue())
        if workbook:
            stream = BytesIO()
            workbook.save(stream)
            archive.writestr('research.xlsx', stream.getvalue())
        manifest = []
        for photo in photos:
            path = photo_path(photo['storage_key'])
            suffix = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}[photo['mime_type']]
            name = f"photos/{photo['run_id']}/{photo['id']}{suffix}"
            exists = path.is_file()
            manifest.append({'id': str(photo['id']), 'run_id': str(photo['run_id']), 'sha256': photo['sha256'],
                             'file': name, 'available': exists, 'included': include_photos and exists})
            if include_photos and exists:
                archive.write(path, name)
        archive.writestr('photos_manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr('README.txt', 'UTF-8 CSV; data.json хранит полные значения без ограничений Excel.\n'
            'NULL времени означает отсутствие замера, а не нулевое время.\n'
            'Barcode: client_e2e_ms — исторический замер от начала попытки; app_e2e_ms — новый замер от декодирования до отображения успешного персонализированного анализа; client_detection_ms — от начала попытки до декодирования; failure_response_ms — от начала попытки до отображения неуспешного результата. Не объединять эти метрики.\n'
            'Recall/Precision рассчитываются вне приложения по подтверждённым E-парам; e_detections.csv содержит пары и флаги включения.\n'
            'personal_e_answer — независимый ответ разметчика; неопределенные и неподтвержденные пары исключаются, независимо от статуса остальных E-кодов.\n'
            'validation_source: personal_review — новая поэлементная разметка; legacy — исторический эталон, не перепроверенный автоматически; unreviewed — нет эталона. Исторический confirmed сравнивается только по кодам профиля. Дополнительные полные списки находятся в validations.csv/data.json (legacy_ground_truth_e_codes после перепроверки или явного редактирования); предыдущие версии остаются в аудите.\n'
            'Коды сопоставляются после канонизации, без автоматического наследования между родительскими и дочерними кодами.\n'
            'checks.csv: одна итоговая запись на метод; повторы включены только в UTCT. Неуспешные, прерванные, пропущенные и незавершенные проверки не включаются в медианы успешных проверок.\n'
            'Основной расчет качества: include_primary (одна пара продукт × E-код на метод по принятому итоговому успешному результату). Дополнительный расчет: include_supplementary (основные пары и FN итоговых неуспешных технических проверок с подтвержденным эталоном). Промежуточные попытки не экспортируются.\n'
            'Отсутствие продукта/состава в OFF учитывается в доле неуспешных проверок отдельно от технических сбоев; в дополнительный расчет качества входят только технические сбои с подтвержденным эталоном.\n'
            'Достаточность непустого состава OFF не установлена независимо: NULL означает неизвестно, а не пригодный состав.\n'
            'Порядок comparison: manual → app; времена зависят от повторного знакомства с этикеткой.\n'
            'Значения CSV/XLSX, похожие на формулы, экранированы апострофом.\n')
