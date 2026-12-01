"""Lossless JSON plus flat CSV/XLSX sheets, with spreadsheet formula protection."""
import csv
import json
import re
from io import StringIO, BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from app.services.research_storage import photo_path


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
    """Flat stage and attempt records; pair-level outcomes only with confirmed truth."""
    identity={k:run.get(k) for k in ('participant_id','participant_number','study_id','case_id','protocol_version')}
    identity['research_run_id']=run['id']
    codes=[item['e_code'] for item in run.get('exclusions',[])]
    validation=run.get('validation') or {}
    confirmed=validation.get('status')=='confirmed'
    truth=set(validation.get('ground_truth_e_codes') or [])
    checks,pairs=[],[]
    for method,prefix,attempts in (('manual','manual',[]),('ocr','app',run.get('attempts',[])),('barcode','barcode',run.get('barcode_attempts',[]))):
        started,finished=run.get(prefix+'_started_at'),run.get(prefix+'_finished_at')
        if started is None and not attempts: continue
        selected=run.get('selected_attempt_id') if method=='ocr' else None
        aborted=run.get('stage')=='aborted' and run.get('aborted_stage')==prefix+'_active'
        successes=[a for a in attempts if a.get('status')=='success' and (a.get('result') or {}).get('analysis') and a.get('displayed_at')]
        if method=='ocr': success=any(a.get('id')==selected for a in successes)
        elif method=='barcode':
            success=bool(successes)
            # Deterministic first successful displayed result, never best-scoring.
            selected=successes[0]['id'] if successes else None
        else: success=finished is not None and not aborted
        task_complete=finished is not None and not aborted
        checks.append({**identity,'record_type':'task','run_id':run['id'],'method':method,
            'task_started_at':started,'task_finished_at':finished,'task_duration_ms':run.get(prefix+'_duration_ms'),
            'status':'interrupted' if aborted else ('success' if success else 'failed') if finished is not None else 'incomplete',
            'selected_e_codes':codes,'user_answers':run.get('manual_answers') if method=='manual' else None,
            'external_search_used':run.get('external_search_used') if method=='manual' else None,
            'fallback_used':False,'error_reason':run.get('error_reason') if aborted else None})
        for a in attempts:
            result=a.get('result') or {}
            analysis=result.get('analysis') or {}
            analysis_success=a.get('status')=='success' and bool(analysis)
            delivered=analysis_success and a.get('displayed_at') is not None
            raw_detected=result.get('app_detected_e_codes')
            if raw_detected is None and analysis:
                raw_detected=sorted({m['code'].upper() for m in analysis.get('matched',[]) if m.get('code')})
            detected=set(raw_detected or []) & set(codes) if analysis else set()
            found=a.get('product_found')
            available=a.get('ingredients_available')
            if method=='barcode' and found is None: found=result.get('productFound')
            if method=='barcode' and available is None and found: available=bool((result.get('ingredientsText') or '').strip())
            e2e=a.get('app_e2e_ms')
            terminal=a.get('status') not in ('processing','scanning','lookup')
            checks.append({**identity,'record_type':'attempt','run_id':a['id'],'method':method,
                'input_method':a.get('capture_source') if method=='ocr' else 'barcode',
                'analysis_started_at':a.get('started_at') if method=='ocr' else a.get('detected_at'),
                'result_displayed_at':a.get('displayed_at'),'app_e2e_ms':e2e if delivered else None,
                'failure_response_ms':(e2e if method=='ocr' else a.get('failure_response_ms')) if not delivered else None,
                'attempt_elapsed_ms':elapsed_ms(a.get('started_at'),a.get('finished_at')),
                'barcode_decoded_at':a.get('detected_at'),'detection_ms':a.get('client_detection_ms'),
                'lookup_ms':a.get('lookup_ms'),'server_processing_ms':a.get('server_processing_ms'),
                'product_found':found,'ingredients_available':available,'ingredients_sufficient':a.get('ingredients_sufficient'),
                'analysis_success':analysis_success if terminal else None,'successful_check':delivered if terminal else None,
                'selected_for_task':a['id']==selected,
                'status':{'product_not_found':'no_data','composition_missing':'insufficient_data'}.get(a.get('status'),a.get('status')),
                'error_reason':a.get('error'),'retry_of_run_id':a.get('retry_of_run_id'),'fallback_used':False,
                'selected_e_codes':codes,'raw_ingredient_text':result.get('raw_ingredient_text') if method=='ocr' else result.get('ingredientsText'),
                'normalized_ingredients':analysis.get('tokens'),'app_detected_e_codes':raw_detected,
                'matched_restrictions':sorted(detected) if analysis else None,'photo_id':a.get('photo_id'),
                'app_version':a.get('app_version'),'pipeline_version':a.get('pipeline_version'),'catalog_version':a.get('catalog_version')})
            for code in codes:
                actual=code in truth if confirmed else None
                predicted=code in detected if analysis else None
                outcome=None
                if confirmed and delivered:
                    outcome=('TP' if predicted else 'FN') if actual else ('FP' if predicted else 'TN')
                elif confirmed and terminal:
                    if actual: outcome='TP' if predicted else 'FN'
                    elif predicted: outcome='FP'
                pairs.append({**identity,'run_id':a['id'],'method':method,'e_code':code,
                    'ground_truth_present':actual,'detected':predicted,'classification':outcome,
                    'validation_status':validation.get('status'),'completed_check':delivered,
                    'include_primary':confirmed and delivered and task_complete and a['id']==selected,
                    'include_supplementary':confirmed and terminal,
                    'selected_for_task':a['id']==selected})
    case={**identity,'case_title':run.get('case_title'),'selected_e_codes':codes,
        'photo_ids':[p.get('id') for p in run.get('photos',[])],
        'verified_label_text':validation.get('verified_label_text'),'ground_truth_e_codes':validation.get('ground_truth_e_codes'),
        'validation_status':validation.get('status'),'user_label_text':run.get('user_label_text')}
    return checks,pairs,case


def sheets(details):
    output = {key: [] for key in ('runs', 'answers', 'attempts', 'photos', 'validations', 'audit', 'barcode_attempts', 'satisfaction', 'checks', 'e_detections', 'cases')}
    rated = set()
    for run in details:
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
            output['validations'].append(run['validation'])
    return output


def write_export(target: Path, details: list, photos: list, include_photos: bool, excel: bool):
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
            'Recall/Precision рассчитываются вне приложения по подтверждённым эталонам; e_detections.csv содержит пары и флаги включения.\n'
            'checks.csv: record_type=task — UTCT один раз на этап; record_type=attempt — технические попытки. Interrupted/failed не включаются в медианы успешных проверок.\n'
            'Основной расчет качества: include_primary (одна пара продукт × E-код на метод, выбранная OCR-попытка или первая успешно отображенная Barcode-попытка завершенного этапа). Дополнительный расчет: include_supplementary (все валидные завершенные попытки с эталоном).\n'
            'Достаточность непустого состава OFF не установлена независимо: NULL означает неизвестно, а не пригодный состав.\n'
            'Порядок comparison: manual → app; времена зависят от повторного знакомства с этикеткой.\n'
            'Значения CSV/XLSX, похожие на формулы, экранированы апострофом.\n')
