from copy import deepcopy

from fastapi.responses import Response

from src.services.retraction_guard import OPERATION_LOCK
from src.services.reviews import review_info
from src.services.runs import export_table, get_run, run_info
from src.utils.csv_files import write_rows


def report_detail(session, run_id, actor):
    with OPERATION_LOCK:
        run, review = get_run(session, run_id, actor)
        info = run_info(run, review)
        result = deepcopy(run.result)
        error = run.error
        review_data = review_info(review) if review else None
    return {**info, 'result': result, 'error': error, 'review': review_data}


def report_csv(session, run_id, key, actor):
    with OPERATION_LOCK:
        table = export_table(session, run_id, key, actor)
        content = write_rows(table['columns'], table['rows'])
    return Response(content, media_type='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="run-{run_id}-{table["key"]}.csv"'})
