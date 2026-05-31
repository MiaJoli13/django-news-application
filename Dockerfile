FROM python:3.12

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

ENV USE_SQLITE=1
ENV DJANGO_SETTINGS_MODULE=config.settings

EXPOSE 8000

RUN python manage.py migrate --noinput

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
