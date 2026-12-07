"""Extract a bounded CSV excerpt from the MICrONS v661 example meshwork."""
import argparse
import csv
import json
from pathlib import Path

from catalog import file_digest, json_write


def extract(source, output, limit=64):
    import h5py

    if not 1 <= limit <= 10000 or source.resolve() == output.resolve():
        raise ValueError('Choose a separate output and 1–10000 rows per direction')
    output.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(source, 'r') as data, output.open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(('relationship', 'synapse_id', 'pre_root_id', 'post_root_id', 'x', 'y', 'z'))
        for group, relation in (('pre_syn', 'outgoing'), ('post_syn', 'incoming')):
            rows = json.loads(data[f'annotations/{group}/data'][()])
            for key in sorted(rows['id'], key=int)[:limit]:
                writer.writerow((relation, rows['id'][key], rows['pre_pt_root_id'][key],
                                 rows['post_pt_root_id'][key], *rows['ctr_pt_position'][key]))
    json_write(output.with_suffix('.json'), {
        'source_sha256': file_digest(source), 'limit_per_direction': limit,
        'coordinate_system': 'MICrONS minnie65 v661 meshwork ctr_pt_position',
        'units': 'native annotation voxel indices', 'ids': 'read IDs as strings in Javascript',
        'selection': 'First rows sorted by original row index within each direction, no coordinate transform',
    })


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--limit', type=int, default=64)
    extract(**vars(parser.parse_args()))
