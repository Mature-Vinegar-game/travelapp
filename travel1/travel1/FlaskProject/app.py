from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os
import requests
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///tourism.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# 百度API配置 - 分离前后端AK
BAIDU_BROWSER_AK = 'MuPdAUNjAPEaBj79F5evCuDRcgPbeAqO'  # 用于前端地图显示
BAIDU_SERVER_AK = '1YuyhUwahnMC3oGgZHhVMF1aIaZwa409'     # 用于后端地点检索
BAIDU_MAP_URL = 'https://api.map.baidu.com'


# 数据库模型定义
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Attraction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200))
    content = db.Column(db.Text)
    image_url = db.Column(db.String(300))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    user = db.relationship('User', backref='attractions')


class Hotel(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(200), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    stars = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text)
    image_url = db.Column(db.String(300))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    location = db.Column(db.String(100))  # 新增：城市字段


class RoomType(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    hotel_id = db.Column(db.Integer, db.ForeignKey('hotel.id'), nullable=False)
    type_name = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    hotel = db.relationship('Hotel', backref='room_types')


class HotelBooking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    room_type_id = db.Column(db.Integer, db.ForeignKey('room_type.id'), nullable=False)
    check_in = db.Column(db.Date, nullable=False)
    check_out = db.Column(db.Date, nullable=False)
    guests = db.Column(db.Integer, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='bookings')
    room_type = db.relationship('RoomType', backref='bookings')


class Bill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('hotel_booking.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_status = db.Column(db.String(20), default='unpaid')
    payment_date = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    booking = db.relationship('HotelBooking', backref='bill')


class HotelReview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    hotel_id = db.Column(db.Integer, db.ForeignKey('hotel.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# 百度API函数 - 优化版本（限制检索数量）
def get_attractions_by_location(location, page_size=10, page_num=0):
    """通过百度API获取景点数据 - 限制数量节省配额"""
    url = f'{BAIDU_MAP_URL}/place/v2/search'
    params = {
        'query': '景点',
        'region': location,
        'output': 'json',
        'ak': BAIDU_SERVER_AK,  # 修改这里：使用服务端AK
        'page_size': page_size,
        'page_num': page_num,
        'city_limit': True,
        'scope': 2
    }

    try:
        print(f"正在从百度API获取 {location} 的景点数据 (数量: {page_size})...")
        response = requests.get(url, params=params, timeout=8)  # 缩短超时时间
        data = response.json()

        status = data.get('status')
        message = data.get('message', '')

        if status == 0:
            results = data.get('results', [])
            total = data.get('total', 0)
            print(f"成功获取 {len(results)} 个景点 (总计: {total})")
            return results
        else:
            print(f"百度API错误 - 状态码: {status}, 消息: {message}")
            return []

    except requests.exceptions.Timeout:
        print(f"API请求超时: {location} (8秒)")
        return []
    except requests.exceptions.ConnectionError:
        print(f"网络连接错误: {location}")
        return []
    except Exception as e:
        print(f"API请求异常: {e}")
        return []


def get_hotels_by_location(location, page_size=10, page_num=0):
    """通过百度API获取酒店数据 - 限制数量节省配额"""
    """通过百度API获取酒店数据 - 使用服务端AK"""
    url = f'{BAIDU_MAP_URL}/place/v2/search'
    params = {
        'query': '酒店',
        'region': location,
        'output': 'json',
        'ak': BAIDU_SERVER_AK,  # 修改这里：使用服务端AK
        'page_size': page_size,
        'page_num': page_num,
        'city_limit': True,
        'scope': 2
    }

    try:
        print(f"正在从百度API获取 {location} 的酒店数据 (数量: {page_size})...")
        response = requests.get(url, params=params, timeout=8)
        data = response.json()

        status = data.get('status')
        message = data.get('message', '')

        if status == 0:
            results = data.get('results', [])
            total = data.get('total', 0)
            print(f"成功获取 {len(results)} 个酒店 (总计: {total})")
            return results
        else:
            print(f"百度API错误 - 状态码: {status}, 消息: {message}")
            return []

    except requests.exceptions.Timeout:
        print(f"API请求超时: {location} (8秒)")
        return []
    except Exception as e:
        print(f"API请求异常: {e}")
        return []


def get_coordinates_by_address(address, city=None):
    """通过地址获取经纬度"""
    url = f'{BAIDU_MAP_URL}/geocoding/v3/'
    params = {
        'address': address,
        'output': 'json',
        'ak': BAIDU_SERVER_AK,  # 修改这里：使用服务端AK
    }
    if city:
        params['city'] = city

    try:
        response = requests.get(url, params=params)
        data = response.json()

        if data.get('status') == 0:
            location = data['result']['location']
            return location['lng'], location['lat']
        else:
            print(f"地理编码错误: {data.get('message')}")
            return None, None
    except Exception as e:
        print(f"地理编码请求错误: {e}")
        return None, None


# 创建数据库表
with app.app_context():
    db.create_all()


# 主页路由
@app.route('/')
def index():
    # 获取轮播图信息
    carousel_images = [
        {'url': '/static/images/carousel1.jpg', 'title': '探索世界'},
        {'url': '/static/images/carousel2.jpg', 'title': '豪华酒店'},
        {'url': '/static/images/carousel3.jpg', 'title': '美食之旅'}
    ]

    # 获取最新景点
    latest_attractions = Attraction.query.order_by(Attraction.created_at.desc()).limit(3).all()

    # 获取推荐酒店
    featured_hotels = Hotel.query.order_by(Hotel.stars.desc()).limit(3).all()

    return render_template('index.html',
                           carousel_images=carousel_images,
                           latest_attractions=latest_attractions,
                           featured_hotels=featured_hotels)


# 登录路由
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['username'] = user.username
            flash('登录成功!', 'success')
            return redirect(url_for('index'))
        else:
            flash('用户名或密码错误!', 'error')

    return render_template('login.html')


# 注册路由
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if password != confirm_password:
            flash('两次输入的密码不一致!', 'error')
            return render_template('register.html')

        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('用户名已存在!', 'error')
            return render_template('register.html')

        hashed_password = generate_password_hash(password)
        new_user = User(username=username, email=email, password=hashed_password)

        db.session.add(new_user)
        db.session.commit()

        flash('注册成功，请登录!', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/admin/room-type/<int:room_type_id>/delete')
def delete_room_type(room_type_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    room_type = RoomType.query.get_or_404(room_type_id)
    db.session.delete(room_type)
    db.session.commit()

    flash('房间类型删除成功!', 'success')
    return redirect(url_for('admin_room_types'))


# 退出登录
@app.route('/logout')
def logout():
    session.clear()
    flash('您已成功退出登录!', 'success')
    return redirect(url_for('index'))


# 景点导航页面 - 优化版本
@app.route('/attractions')
def attractions():
    location = request.args.get('location', '北京').strip()

    # 输入验证
    if not location or len(location) < 2:
        flash('请输入有效的城市名称', 'error')
        return render_template('attractions.html', attractions=[], current_location=location)

    print(f"搜索景点 - 城市: {location}")

    # 先检查数据库中是否已有该城市的景点数据
    existing_attractions = Attraction.query.filter_by(location=location).limit(20).all()

    if existing_attractions:
        print(f"从数据库加载 {len(existing_attractions)} 个已有景点")
        return render_template('attractions.html',
                               attractions=existing_attractions,
                               current_location=location)

    # 如果没有缓存数据，从百度API获取（限制数量）
    api_attractions = get_attractions_by_location(location, page_size=10)

    attractions_list = []
    for attr in api_attractions:
        # 获取经纬度
        lng = attr.get('location', {}).get('lng')
        lat = attr.get('location', {}).get('lat')

        new_attraction = Attraction(
            name=attr.get('name', '未知景点'),
            location=location,
            address=attr.get('address', '地址未知'),
            content=attr.get('detail_info', {}).get('description', '暂无详细介绍'),
            latitude=lat,
            longitude=lng,
            user_id=1  # 默认管理员ID
        )
        db.session.add(new_attraction)
        attractions_list.append(new_attraction)

    # 提交数据库更改
    try:
        db.session.commit()
        print(f"成功保存 {len(attractions_list)} 个景点到数据库")
    except Exception as e:
        db.session.rollback()
        print(f"数据库保存失败: {e}")

    return render_template('attractions.html',
                           attractions=attractions_list,
                           current_location=location)


# 景点详情页
@app.route('/attraction/<int:attraction_id>')
def attraction_detail(attraction_id):
    attraction = Attraction.query.get_or_404(attraction_id)
    return render_template('attraction_detail.html',
                           attraction=attraction,
                           baidu_ak=BAIDU_BROWSER_AK)


# 酒店列表页 - 优化版本
@app.route('/hotels')
def hotels():
    location = request.args.get('location', '北京').strip()

    if not location or len(location) < 2:
        flash('请输入有效的城市名称', 'error')
        return render_template('hotels.html', hotels=[], current_location=location)

    print(f"搜索酒店 - 城市: {location}")

    # 先检查数据库中是否已有该城市的酒店数据
    existing_hotels = Hotel.query.filter_by(location=location).limit(20).all()

    if existing_hotels:
        print(f"从数据库加载 {len(existing_hotels)} 个已有酒店")
        return render_template('hotels.html',
                               hotels=existing_hotels,
                               current_location=location)

    # 如果没有缓存数据，从百度API获取（限制数量）
    api_hotels = get_hotels_by_location(location, page_size=10)

    hotels_list = []
    for hotel_data in api_hotels:
        # 获取经纬度
        lng = hotel_data.get('location', {}).get('lng')
        lat = hotel_data.get('location', {}).get('lat')

        new_hotel = Hotel(
            name=hotel_data.get('name', '未知酒店'),
            address=hotel_data.get('address', '地址未知'),
            phone=hotel_data.get('telephone', '暂无电话'),
            stars=3,  # 默认3星
            description=hotel_data.get('detail_info', {}).get('description', '暂无详细介绍'),
            latitude=lat,
            longitude=lng,
            location=location  # 设置城市字段
        )
        db.session.add(new_hotel)
        hotels_list.append(new_hotel)

    # 提交数据库更改
    try:
        db.session.commit()
        print(f"成功保存 {len(hotels_list)} 个酒店到数据库")
    except Exception as e:
        db.session.rollback()
        print(f"数据库保存失败: {e}")

    return render_template('hotels.html',
                           hotels=hotels_list,
                           current_location=location)


# 酒店详情页
@app.route('/hotel/<int:hotel_id>')
def hotel_detail(hotel_id):
    hotel = Hotel.query.get_or_404(hotel_id)
    room_types = RoomType.query.filter_by(hotel_id=hotel_id).all()
    reviews = HotelReview.query.filter_by(hotel_id=hotel_id).all()

    return render_template('hotel_detail.html',
                           hotel=hotel,
                           room_types=room_types,
                           reviews=reviews,
                           baidu_ak=BAIDU_BROWSER_AK)


# 酒店预订
@app.route('/hotel/<int:hotel_id>/book', methods=['POST'])
def book_hotel(hotel_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    room_type_id = request.form.get('room_type_id')
    check_in = request.form.get('check_in')
    check_out = request.form.get('check_out')
    guests = request.form.get('guests')

    # 计算总价
    room_type = RoomType.query.get(room_type_id)
    check_in_date = datetime.strptime(check_in, '%Y-%m-%d').date()
    check_out_date = datetime.strptime(check_out, '%Y-%m-%d').date()
    nights = (check_out_date - check_in_date).days
    total_price = room_type.price * nights

    new_booking = HotelBooking(
        user_id=session['user_id'],
        room_type_id=room_type_id,
        check_in=check_in_date,
        check_out=check_out_date,
        guests=guests,
        total_price=total_price
    )

    db.session.add(new_booking)
    db.session.commit()

    # 创建账单
    new_bill = Bill(
        booking_id=new_booking.id,
        amount=total_price
    )

    db.session.add(new_bill)
    db.session.commit()

    flash('预订成功!', 'success')
    return redirect(url_for('booking_confirmation', booking_id=new_booking.id))


# 预订确认页面
@app.route('/booking/<int:booking_id>/confirmation')
def booking_confirmation(booking_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    booking = HotelBooking.query.get_or_404(booking_id)

    if booking.user_id != session['user_id']:
        flash('无权访问此订单!', 'error')
        return redirect(url_for('index'))

    return render_template('booking_confirmation.html', booking=booking)


# 用户账单页面
@app.route('/bills')
def user_bills():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    bookings = HotelBooking.query.filter_by(user_id=session['user_id']).all()
    booking_ids = [booking.id for booking in bookings]
    bills = Bill.query.filter(Bill.booking_id.in_(booking_ids)).all()

    return render_template('bills.html', bills=bills)


# 支付账单
@app.route('/bill/<int:bill_id>/pay')
def pay_bill(bill_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    bill = Bill.query.get_or_404(bill_id)
    booking = HotelBooking.query.get(bill.booking_id)
    if booking.user_id != session['user_id']:
        flash('无权操作此账单!', 'error')
        return redirect(url_for('index'))

    bill.payment_status = 'paid'
    bill.payment_date = datetime.utcnow()
    booking.status = 'confirmed'

    db.session.commit()

    flash('支付成功!', 'success')
    return redirect(url_for('user_bills'))


# 管理员路由 - 酒店管理
@app.route('/admin/hotels')
def admin_hotels():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    hotels_list = Hotel.query.all()
    return render_template('admin/hotels.html', hotels=hotels_list)


# 管理员路由 - 房间类型管理
@app.route('/admin/room-types')
def admin_room_types():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    room_types = RoomType.query.all()
    hotels = Hotel.query.all()

    return render_template('admin/room_types.html',
                           room_types=room_types,
                           hotels=hotels)


# 添加房间类型
@app.route('/admin/room-type/add', methods=['POST'])
def add_room_type():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    hotel_id = request.form.get('hotel_id')
    type_name = request.form.get('type_name')
    price = request.form.get('price')
    description = request.form.get('description')

    new_room_type = RoomType(
        hotel_id=hotel_id,
        type_name=type_name,
        price=price,
        description=description
    )

    db.session.add(new_room_type)
    db.session.commit()

    flash('房间类型添加成功!', 'success')
    return redirect(url_for('admin_room_types'))


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=True)