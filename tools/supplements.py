"""Optional exhibits. Ordinary cases need no registration."""
import stone_case

EXHIBITS = {(stone_case.ID, stone_case.BATCH): stone_case}


def supplement(cid, batch):
    return EXHIBITS.get((cid, batch))
