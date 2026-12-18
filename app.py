"""Hệ thống quản lý quán ăn - Streamlit + SQLite
Chạy: streamlit run app.py
Tài khoản chủ quán mặc định: admin / admin123
"""
import hashlib
import sqlite3
from datetime import datetime

import pandas as pd
import streamlit as st

DB = "quan_an.db"
CATEGORIES = ["Món ăn", "Thức uống", "Tráng miệng"]
STATUSES = ["Chờ xử lý", "Đang chế biến", "Hoàn thành", "Đã hủy"]

SEED_MENU = [
    # Món ăn (8)
    ("Phở bò", "Món ăn", 45000, "Nước dùng hầm xương 12 tiếng"),
    ("Bún chả", "Món ăn", 50000, "Chả nướng than hoa, bún tươi"),
    ("Cơm tấm sườn", "Món ăn", 45000, "Sườn nướng, bì, chả trứng"),
    ("Bánh mì thịt", "Món ăn", 25000, "Bánh mì giòn, pate, thịt nguội"),
    ("Mì xào hải sản", "Món ăn", 55000, "Tôm, mực, rau củ"),
    ("Gỏi cuốn", "Món ăn", 30000, "Tôm thịt, rau thơm, nước chấm"),
    ("Hủ tiếu Nam Vang", "Món ăn", 45000, "Tôm, thịt bằm, gan"),
    ("Bún bò Huế", "Món ăn", 50000, "Cay nhẹ, giò heo, chả cua"),
    # Thức uống (7)
    ("Trà đào cam sả", "Thức uống", 30000, ""),
    ("Trà sữa trân châu", "Thức uống", 35000, ""),
    ("Cà phê sữa đá", "Thức uống", 25000, ""),
    ("Nước cam ép", "Thức uống", 30000, ""),
    ("Sinh tố bơ", "Thức uống", 35000, ""),
    ("Nước dừa tươi", "Thức uống", 25000, ""),
    ("Soda chanh dây", "Thức uống", 28000, ""),
    # Tráng miệng (3)
    ("Chè khúc bạch", "Tráng miệng", 30000, ""),
    ("Bánh flan", "Tráng miệng", 20000, ""),
    ("Kem dừa", "Tráng miệng", 25000, ""),
]


# ---------------------------------------------------------------- Database
def get_conn():
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


def init_db():
    with get_conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'owner'
            );
            CREATE TABLE IF NOT EXISTS menu_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL CHECK(price >= 0),
                description TEXT DEFAULT '',
                available INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS orders(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                phone TEXT,
                table_no TEXT,
                status TEXT NOT NULL DEFAULT 'Chờ xử lý',
                total INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS order_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id),
                item_id INTEGER NOT NULL REFERENCES menu_items(id),
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                unit_price INTEGER NOT NULL
            );
            """
        )
        if c.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO menu_items(name, category, price, description) VALUES(?,?,?,?)",
                SEED_MENU,
            )
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            c.execute(
                "INSERT INTO users(username, password_hash, role) VALUES(?,?,'owner')",
                ("admin", hash_pw("admin123")),
            )


def query_df(sql, params=()):
    with get_conn() as c:
        return pd.read_sql_query(sql, c, params=params)


def vnd(n) -> str:
    return f"{int(n):,}đ".replace(",", ".")


# ---------------------------------------------------------------- Khách hàng
def page_customer():
    st.title("🍜 Đặt món online")
    st.session_state.setdefault("reset", 0)
    menu = query_df("SELECT * FROM menu_items WHERE available = 1")

    tabs = st.tabs(CATEGORIES)
    for tab, cat in zip(tabs, CATEGORIES):
        with tab:
            for _, r in menu[menu.category == cat].iterrows():
                c1, c2 = st.columns([4, 1])
                c1.markdown(f"**{r['name']}** — {vnd(r['price'])}")
                if r["description"]:
                    c1.caption(r["description"])
                c2.number_input(
                    "SL", 0, 20, 0, key=f"qty_{r['id']}_{st.session_state.reset}",
                    label_visibility="collapsed",
                )

    # Giỏ hàng
    cart = []
    for _, r in menu.iterrows():
        q = st.session_state.get(f"qty_{r['id']}_{st.session_state.reset}", 0)
        if q > 0:
            cart.append((int(r["id"]), r["name"], q, int(r["price"])))
    total = sum(q * p for _, _, q, p in cart)

    st.divider()
    st.subheader("🛒 Giỏ hàng")
    if not cart:
        st.info("Chưa chọn món nào.")
        return
    st.dataframe(
        pd.DataFrame(
            [{"Món": n, "SL": q, "Đơn giá": vnd(p), "Thành tiền": vnd(q * p)} for _, n, q, p in cart]
        ),
        hide_index=True, width="stretch",
    )
    st.markdown(f"### Tổng: {vnd(total)}")

    with st.form("checkout"):
        name = st.text_input("Họ tên *")
        phone = st.text_input("Số điện thoại")
        table_no = st.text_input("Số bàn")
        if st.form_submit_button("Đặt món", type="primary"):
            if not name.strip():
                st.error("Vui lòng nhập họ tên.")
            else:
                with get_conn() as c:
                    cur = c.execute(
                        "INSERT INTO orders(customer_name, phone, table_no, total, created_at) VALUES(?,?,?,?,?)",
                        (name.strip(), phone, table_no, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                    )
                    c.executemany(
                        "INSERT INTO order_items(order_id, item_id, quantity, unit_price) VALUES(?,?,?,?)",
                        [(cur.lastrowid, i, q, p) for i, _, q, p in cart],
                    )
                st.session_state.reset += 1
                st.session_state.last_order = cur.lastrowid
                st.rerun()


# ---------------------------------------------------------------- Chủ quán
def owner_login():
    st.title("🔐 Đăng nhập chủ quán")
    with st.form("login"):
        u = st.text_input("Tên đăng nhập")
        p = st.text_input("Mật khẩu", type="password")
        if st.form_submit_button("Đăng nhập"):
            df = query_df(
                "SELECT * FROM users WHERE username=? AND password_hash=? AND role='owner'",
                (u, hash_pw(p)),
            )
            if len(df):
                st.session_state.is_owner = True
                st.rerun()
            else:
                st.error("Sai tên đăng nhập hoặc mật khẩu.")


def tab_orders():
    status_filter = st.multiselect("Lọc trạng thái", STATUSES, default=STATUSES[:2])
    orders = query_df("SELECT * FROM orders ORDER BY id DESC")
    if status_filter:
        orders = orders[orders.status.isin(status_filter)]
    st.dataframe(orders, hide_index=True, width="stretch")
    if orders.empty:
        return
    oid = st.selectbox("Chọn đơn", orders.id.tolist())
    items = query_df(
        """SELECT m.name AS Món, oi.quantity AS SL, oi.unit_price AS 'Đơn giá'
           FROM order_items oi JOIN menu_items m ON m.id = oi.item_id
           WHERE oi.order_id = ?""", (oid,))
    st.table(items)
    cur_status = orders[orders.id == oid].status.iloc[0]
    new_status = st.selectbox("Trạng thái mới", STATUSES, index=STATUSES.index(cur_status))
    if st.button("Cập nhật trạng thái"):
        with get_conn() as c:
            c.execute("UPDATE orders SET status=? WHERE id=?", (new_status, int(oid)))
        st.rerun()


def tab_menu():
    st.subheader("Thực đơn hiện tại")
    df = query_df("SELECT id, name, category, price, description, available FROM menu_items")
    df["available"] = df["available"].astype(bool)
    edited = st.data_editor(
        df, hide_index=True, width="stretch", disabled=["id"],
        column_config={
            "category": st.column_config.SelectboxColumn("category", options=CATEGORIES),
            "price": st.column_config.NumberColumn("price", min_value=0, step=1000),
        },
    )
    if st.button("💾 Lưu thay đổi"):
        with get_conn() as c:
            for _, r in edited.iterrows():
                c.execute(
                    "UPDATE menu_items SET name=?, category=?, price=?, description=?, available=? WHERE id=?",
                    (r["name"], r["category"], int(r["price"]), r["description"] or "", int(r["available"]), int(r["id"])),
                )
        st.success("Đã lưu.")

    st.subheader("Thêm món mới")
    with st.form("add_item", clear_on_submit=True):
        n = st.text_input("Tên món")
        cat = st.selectbox("Loại", CATEGORIES)
        price = st.number_input("Giá (VNĐ)", 0, step=1000)
        desc = st.text_input("Mô tả")
        if st.form_submit_button("Thêm") and n.strip():
            with get_conn() as c:
                c.execute(
                    "INSERT INTO menu_items(name, category, price, description) VALUES(?,?,?,?)",
                    (n.strip(), cat, int(price), desc),
                )
            st.rerun()
    st.caption("Mẹo: bỏ tick 'available' để ẩn món (hết hàng) thay vì xoá, giữ nguyên lịch sử đơn.")


def tab_revenue():
    done = query_df("SELECT * FROM orders WHERE status = 'Hoàn thành'")
    c1, c2 = st.columns(2)
    c1.metric("Doanh thu", vnd(done.total.sum() if len(done) else 0))
    c2.metric("Số đơn hoàn thành", len(done))
    if done.empty:
        st.info("Chưa có đơn hoàn thành.")
        return
    done["Ngày"] = done.created_at.str[:10]
    st.subheader("Doanh thu theo ngày")
    st.bar_chart(done.groupby("Ngày").total.sum())
    st.subheader("Món bán chạy")
    top = query_df(
        """SELECT m.name AS Món, m.category AS Loại, SUM(oi.quantity) AS 'Số lượng'
           FROM order_items oi
           JOIN orders o ON o.id = oi.order_id
           JOIN menu_items m ON m.id = oi.item_id
           WHERE o.status = 'Hoàn thành'
           GROUP BY m.id ORDER BY 3 DESC""")
    st.dataframe(top, hide_index=True, width="stretch")


def page_owner():
    if not st.session_state.get("is_owner"):
        owner_login()
        return
    st.title("👨‍🍳 Quản lý quán")
    if st.sidebar.button("Đăng xuất"):
        st.session_state.is_owner = False
        st.rerun()
    t1, t2, t3 = st.tabs(["📋 Đơn hàng", "🍽️ Thực đơn", "📈 Doanh thu"])
    with t1:
        tab_orders()
    with t2:
        tab_menu()
    with t3:
        tab_revenue()


# ---------------------------------------------------------------- Main
def main():
    st.set_page_config(page_title="Quán ăn", page_icon="🍜", layout="wide")
    init_db()
    role = st.sidebar.radio("Bạn là:", ["Khách hàng", "Chủ quán"])
    if st.session_state.get("last_order") and role == "Khách hàng":
        st.sidebar.success(f"Đã đặt đơn #{st.session_state.last_order} thành công!")
    page_customer() if role == "Khách hàng" else page_owner()


if __name__ == "__main__":
    main()