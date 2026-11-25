"""SQL Server admin reporting queries."""
from sqlalchemy import text


def active_user_count(db, threshold_7d):
    active_users_query = text("""
        SELECT COUNT(DISTINCT user_id) FROM (
            SELECT user_id FROM test_sessions WHERE started_at >= :t AND user_id NOT LIKE 'guest-%'
            UNION
            SELECT ps.user_id FROM practice_answers pa
            JOIN practice_sessions ps ON pa.session_id = ps.id
            WHERE pa.created_at >= :t AND ps.user_id NOT LIKE 'guest-%'
        ) as active_base
    """)
    return db.execute(active_users_query, {"t": threshold_7d}).scalar() or 0


def daily_admin_trends(db, threshold_30d):
    user_growth_raw = db.execute(text("""
        SELECT LEFT(created_at, 10) as day, COUNT(*) as count
        FROM users
        WHERE created_at >= :t AND role != 'guest'
        GROUP BY LEFT(created_at, 10)
        ORDER BY day ASC
    """), {"t": threshold_30d}).fetchall()

    # Activity by day
    activity_raw = db.execute(text("""
        SELECT day, SUM(p_count) as practices, SUM(t_count) as tests FROM (
            SELECT LEFT(created_at, 10) as day, COUNT(*) as p_count, 0 as t_count
            FROM practice_answers WHERE created_at >= :t GROUP BY LEFT(created_at, 10)
            UNION ALL
            SELECT LEFT(started_at, 10) as day, 0 as p_count, COUNT(*) as t_count
            FROM test_sessions WHERE started_at >= :t GROUP BY LEFT(started_at, 10)
        ) as daily_activity
        GROUP BY day ORDER BY day ASC
    """), {"t": threshold_30d}).fetchall()
    return user_growth_raw, activity_raw
