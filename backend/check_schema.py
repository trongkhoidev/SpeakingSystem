"""Compare ORM columns with SQL Server INFORMATION_SCHEMA."""
import argparse
import json
import os
import subprocess

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from app.infra.db import Base
from app.infra.db import models  # noqa: F401, fills Base.metadata


def schema_differences(bind):
    with bind.connect() as connection:
        rows = connection.execute(text("""
            SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE, CHARACTER_MAXIMUM_LENGTH,
                   NUMERIC_PRECISION, NUMERIC_SCALE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = 'dbo'
        """)).mappings()
        actual = {(row["TABLE_NAME"], row["COLUMN_NAME"]): row for row in rows}
        differences = []
        for table in Base.metadata.sorted_tables:
            for column in table.columns:
                label = f"{table.name}.{column.name}"
                row = actual.get((table.name, column.name))
                if row is None:
                    differences.append(f"{label}: missing")
                    continue
                declared = column.type.compile(dialect=bind.dialect).lower()
                datatype, _, parameters = declared.partition("(")
                datatype = {"integer": "int", "double precision": "float"}.get(datatype, datatype)
                if row["DATA_TYPE"] != datatype:
                    differences.append(f"{label}: type {row['DATA_TYPE']} != {datatype}")
                if row["IS_NULLABLE"] != ("YES" if column.nullable else "NO"):
                    differences.append(f"{label}: nullable {row['IS_NULLABLE']} != {column.nullable}")
                values = parameters.rstrip(")").split(",") if parameters else []
                if values and datatype in {"varchar", "nvarchar", "varbinary"}:
                    expected = -1 if values[0] == "max" else int(values[0])
                    if expected != row["CHARACTER_MAXIMUM_LENGTH"]:
                        differences.append(f"{label}: length {row['CHARACTER_MAXIMUM_LENGTH']} != {expected}")
                if len(values) == 2 and datatype in {"decimal", "numeric"}:
                    expected = tuple(map(int, values))
                    found = (row["NUMERIC_PRECISION"], row["NUMERIC_SCALE"])
                    if expected != found:
                        differences.append(f"{label}: precision/scale {found} != {expected}")
        # Extra historical columns are preserved by the expand-only migration.
        return differences


def local_url(database):
    """Build a loopback-only connection independent of deployment configuration."""
    password = os.getenv("LOCAL_SQLSERVER_PASSWORD")
    if not password:
        for name in ("MSSQL_SA_PASSWORD", "SA_PASSWORD"):
            result = subprocess.run(["docker", "exec", "english_learning_sqlserver", "printenv", name],
                                    capture_output=True, text=True, check=False)
            if result.returncode == 0:
                password = result.stdout.strip()
                break
    if not password:
        raise RuntimeError("SQL Server password for the local container is unavailable.")
    return URL.create(
        "mssql+pyodbc", username="sa", password=password, host="127.0.0.1", port=1433,
        database=database, query={"driver": "ODBC Driver 18 for SQL Server", "TrustServerCertificate": "yes"},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Name of a database in the local container")
    args = parser.parse_args()
    engine = create_engine(local_url(args.database), hide_parameters=True)
    differences = schema_differences(engine)
    print(json.dumps({"database": args.database, "differences": differences}, indent=2))
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())
