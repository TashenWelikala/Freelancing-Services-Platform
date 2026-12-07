import pyodbc

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort
)

from auth import role_required
from db import get_connection

admin_catalog = Blueprint("admin_catalog", __name__)


CATALOG = {
    "skills": ("Skills", "SkillID", "SkillName"),
    "services": ("Services", "ServiceID", "ServiceName")
}


@admin_catalog.route(
    "/admin/catalog/<kind>",
    methods=["GET", "POST"]
)
@role_required("Admin")
def catalog(kind):

    if kind not in CATALOG:
        abort(404)

    table, id_column, name_column = CATALOG[kind]

    connection = None

    try:

        connection = get_connection()
        cursor = connection.cursor()

        # CREATE, UPDATE AND DELETE

        if request.method == "POST":

            action = request.form.get("action")
            name = request.form.get("name", "").strip()
            description = request.form.get(
                "description", ""
            ).strip()

            item_id = request.form.get("item_id", type=int)

            if action in ("create", "update"):

                if not name or len(name) > 100:
                    flash("Enter a valid name.")
                    return redirect(url_for(
                        "admin_catalog.catalog", kind=kind
                    ))

                if len(description) > 500:
                    flash("Description is too long.")
                    return redirect(url_for(
                        "admin_catalog.catalog", kind=kind
                    ))

            if action == "create":

                cursor.execute(f"""
                    INSERT INTO {table}
                    ({name_column}, Description)
                    VALUES (?, ?)
                """, (name, description))

                message = "Record created successfully."

            elif action == "update" and item_id:

                cursor.execute(f"""
                    UPDATE {table}
                    SET {name_column} = ?,
                        Description = ?
                    WHERE {id_column} = ?
                """, (name, description, item_id))

                message = (
                    "Record updated successfully."
                    if cursor.rowcount != 0
                    else "Record not found."
                )

            elif action == "delete" and item_id:

                cursor.execute(f"""
                    DELETE FROM {table}
                    WHERE {id_column} = ?
                """, (item_id,))

                message = (
                    "Record deleted successfully."
                    if cursor.rowcount != 0
                    else "Record not found."
                )

            else:
                abort(400)

            connection.commit()
            flash(message)

            return redirect(url_for(
                "admin_catalog.catalog", kind=kind
            ))

        # READ AND SEARCH

        search = request.args.get("search", "").strip()

        cursor.execute(f"""
            SELECT
                {id_column} AS ItemID,
                {name_column} AS ItemName,
                Description
            FROM {table}
            WHERE {name_column} LIKE ?
            ORDER BY {name_column}
        """, ("%" + search + "%",))

        records = cursor.fetchall()

        # LOAD RECORD FOR EDITING

        edit_id = request.args.get("edit", type=int)
        edit_item = None

        if edit_id:

            cursor.execute(f"""
                SELECT
                    {id_column} AS ItemID,
                    {name_column} AS ItemName,
                    Description
                FROM {table}
                WHERE {id_column} = ?
            """, (edit_id,))

            edit_item = cursor.fetchone()

        return render_template(
            "admin_catalog.html",
            kind=kind,
            title=table,
            records=records,
            edit_item=edit_item,
            search=search
        )

    except pyodbc.IntegrityError:

        if connection is not None:
            connection.rollback()

        flash(
            "Duplicate name or record is currently in use."
        )

        return redirect(url_for(
            "admin_catalog.catalog", kind=kind
        ))

    except pyodbc.Error:

        if connection is not None:
            connection.rollback()

        return "Database operation failed.", 500

    finally:

        if connection is not None:
            connection.close()