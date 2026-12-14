from dataclasses import dataclass


@dataclass
class Document:
    identifier: str


def extract_documents(source):
    return source.read()


def transform_documents(records):
    return [record.strip() for record in records]


def load_documents(target, records):
    target.write(records)


def run_pipeline(source, target):
    records = extract_documents(source)
    cleaned = transform_documents(records)
    load_documents(target, cleaned)
