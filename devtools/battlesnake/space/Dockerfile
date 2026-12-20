FROM python:3.11-slim
RUN useradd -m snake
WORKDIR /app
COPY snakes.py /app/snakes.py
USER snake
ENV BIND=0.0.0.0
EXPOSE 7860
CMD ["python", "/app/snakes.py", "planner", "7860"]
