from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

instructors_table = db.Table(
    "instructors",
    db.Column("course_id", db.Integer, db.ForeignKey("courses.id"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
)

students_table = db.Table(
    "students",
    db.Column("course_id", db.Integer, db.ForeignKey("courses.id"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
)


class Course(db.Model):
    __tablename__ = "courses"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    code = db.Column(db.String, nullable=False)
    name = db.Column(db.String, nullable=False)
    instructors = db.relationship("User", secondary=instructors_table, back_populates="instructor_courses")
    students = db.relationship("User", secondary=students_table, back_populates="student_courses")
    assignments = db.relationship("Assignment", cascade="delete", back_populates="course")

    def serialize(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "assignments": [a.serialize_without_course() for a in self.assignments],
            "instructors": [u.serialize_without_courses() for u in self.instructors],
            "students": [u.serialize_without_courses() for u in self.students],
        }

    def serialize_simple(self):
        return {"id": self.id, "code": self.code, "name": self.name}


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String, nullable=False)
    netid = db.Column(db.String, nullable=False)
    instructor_courses = db.relationship("Course", secondary=instructors_table, back_populates="instructors")
    student_courses = db.relationship("Course", secondary=students_table, back_populates="students")
    submissions = db.relationship("Submission", cascade="delete", back_populates="user")

    def serialize(self):
        all_courses = list({c.id: c for c in self.instructor_courses + self.student_courses}.values())
        return {
            "id": self.id,
            "name": self.name,
            "netid": self.netid,
            "courses": [c.serialize_simple() for c in all_courses],
        }

    def serialize_without_courses(self):
        return {"id": self.id, "name": self.name, "netid": self.netid}


class Assignment(db.Model):
    __tablename__ = "assignments"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    title = db.Column(db.String, nullable=False)
    due_date = db.Column(db.Integer, nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    course = db.relationship("Course", back_populates="assignments")
    submissions = db.relationship("Submission", cascade="delete", back_populates="assignment")

    def serialize(self):
        return {
            "id": self.id,
            "title": self.title,
            "due_date": self.due_date,
            "course": self.course.serialize_simple(),
        }

    def serialize_without_course(self):
        return {"id": self.id, "title": self.title, "due_date": self.due_date}


class Submission(db.Model):
    __tablename__ = "submissions"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    content = db.Column(db.String, nullable=False)
    score = db.Column(db.Float, nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    user = db.relationship("User", back_populates="submissions")
    assignment_id = db.Column(db.Integer, db.ForeignKey("assignments.id"), nullable=False)
    assignment = db.relationship("Assignment", back_populates="submissions")

    def serialize(self):
        return {
            "id": self.id,
            "content": self.content,
            "score": self.score,
            "user_id": self.user_id,
            "assignment_id": self.assignment_id,
        }

