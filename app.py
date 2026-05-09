import json
import os
from flask import Flask, request
from db import db, Course, User, Assignment, Submission

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False

app = Flask(__name__)

# Database configuration
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///cms.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
 
db.init_app(app)
 
with app.app_context():
    db.drop_all()
    db.create_all()

@app.route("/", methods=["GET"])
def base():
    netid = os.environ.get("NETID", "unknown")
    return f"{netid} was here!", 200

# Read AWS credentials from environment variables so secrets are never hardcoded.
# Set these before running: export AWS_ACCESS_KEY_ID=... etc.
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_S3_BUCKET = os.environ.get("AWS_S3_BUCKET")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
 
def get_s3_client():
    """Return a configured boto3 S3 client using environment credentials."""
    return boto3.client(
        "s3",
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    )
 
 
def upload_file_to_s3(file_obj, filename):
    """
    Upload a file object to S3 and return the public URL.
    The bucket must have public-read ACL enabled, or you must use pre-signed URLs.
    Raises an exception if the upload fails.
    """
    s3 = get_s3_client()
    s3.upload_fileobj(
        file_obj,
        AWS_S3_BUCKET,
        filename,
        ExtraArgs={"ACL": "public-read"},
    )
    url = f"https://{AWS_S3_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{filename}"
    return url

# Course routes
@app.route("/api/courses/")
def get_courses():
    """Return a list of all courses with their assignments, instructors, and students."""
    courses = Course.query.all()
    return json.dumps({"courses": [c.serialize() for c in courses]}), 200
 
 
@app.route("/api/courses/", methods=["POST"])
def create_course():
    """
    Create a new course.
    Requires 'code' and 'name' in the request body.
    Returns the newly created course or a 400 error if fields are missing.
    """
    body = request.get_json()
    code = body.get("code")
    name = body.get("name")
 
    if code is None or name is None:
        return json.dumps({"error": "Missing required field: code or name"}), 400
 
    course = Course(code=code, name=name)
    db.session.add(course)
    db.session.commit()
    return json.dumps(course.serialize()), 201
 
 
@app.route("/api/courses/<int:course_id>/")
def get_course(course_id):
    """
    Return a specific course by ID.
    Returns 404 if the course is not found.
    """
    course = Course.query.filter_by(id=course_id).first()
    if course is None:
        return json.dumps({"error": "Course not found"}), 404
    return json.dumps(course.serialize()), 200
 
 
@app.route("/api/courses/<int:course_id>/", methods=["DELETE"])
def delete_course(course_id):
    """
    Delete a specific course by ID.
    Returns the deleted course or 404 if not found.
    """
    course = Course.query.filter_by(id=course_id).first()
    if course is None:
        return json.dumps({"error": "Course not found"}), 404
 
    serialized = course.serialize()
    db.session.delete(course)
    db.session.commit()
    return json.dumps(serialized), 200

# User routes
@app.route("/api/users/", methods=["POST"])
def create_user():
    """
    Create a new user.
    Requires 'name' and 'netid' in the request body.
    Returns the newly created user or a 400 error if fields are missing.
    """
    body = request.get_json()
    name = body.get("name")
    netid = body.get("netid")
 
    if name is None or netid is None:
        return json.dumps({"error": "Missing required field: name or netid"}), 400
 
    user = User(name=name, netid=netid)
    db.session.add(user)
    db.session.commit()
    return json.dumps(user.serialize()), 201
 
 
@app.route("/api/users/<int:user_id>/")
def get_user(user_id):
    """
    Return a specific user by ID, including all courses they belong to.
    Returns 404 if the user is not found.
    """
    user = User.query.filter_by(id=user_id).first()
    if user is None:
        return json.dumps({"error": "User not found"}), 404
    return json.dumps(user.serialize()), 200
 
# Course membership routes
@app.route("/api/courses/<int:course_id>/add/", methods=["POST"])
def add_user_to_course(course_id):
    """
    Add a user to a course as either a 'student' or 'instructor'.
    Requires 'user_id' and 'type' in the request body.
    Returns the updated course or appropriate error messages.
    """
    course = Course.query.filter_by(id=course_id).first()
    if course is None:
        return json.dumps({"error": "Course not found"}), 404
 
    body = request.get_json()
    user_id = body.get("user_id")
    user_type = body.get("type")
 
    user = User.query.filter_by(id=user_id).first()
    if user is None:
        return json.dumps({"error": "User not found"}), 404
 
    if user_type == "instructor":
        if user not in course.instructors:
            course.instructors.append(user)
    elif user_type == "student":
        if user not in course.students:
            course.students.append(user)
    else:
        return json.dumps({"error": "Invalid type: must be 'student' or 'instructor'"}), 400
 
    db.session.commit()
    return json.dumps(course.serialize()), 200
 
 
@app.route("/api/courses/<int:course_id>/drop/", methods=["POST"])
def drop_user_from_course(course_id):
    """
    Drop a user from a course.
    Requires 'user_id' in the request body.
    Returns the removed user or appropriate error messages.
    """
    course = Course.query.filter_by(id=course_id).first()
    if course is None:
        return json.dumps({"error": "Course not found"}), 404
 
    body = request.get_json()
    user_id = body.get("user_id")
 
    user = User.query.filter_by(id=user_id).first()
    if user is None:
        return json.dumps({"error": "User not found"}), 404
 
    # Check if user is in the course at all (as student or instructor)
    in_course = user in course.students or user in course.instructors
    if not in_course:
        return json.dumps({"error": "User has not been added to this course"}), 404
 
    if user in course.students:
        course.students.remove(user)
    if user in course.instructors:
        course.instructors.remove(user)
 
    db.session.commit()
    return json.dumps(user.serialize_without_courses()), 200

# Assignment routes
@app.route("/api/courses/<int:course_id>/assignment/", methods=["POST"])
def create_assignment(course_id):
    """
    Create an assignment for a specific course.
    Requires 'title' and 'due_date' (Unix time) in the request body.
    Returns the created assignment or a 400/404 error.
    """
    course = Course.query.filter_by(id=course_id).first()
    if course is None:
        return json.dumps({"error": "Course not found"}), 404
 
    body = request.get_json()
    title = body.get("title")
    due_date = body.get("due_date")
 
    if title is None or due_date is None:
        return json.dumps({"error": "Missing required field: title or due_date"}), 400
 
    assignment = Assignment(title=title, due_date=due_date, course_id=course_id)
    db.session.add(assignment)
    db.session.commit()
    return json.dumps(assignment.serialize()), 201
 
 
@app.route("/api/assignments/<int:assignment_id>/", methods=["POST"])
def update_assignment(assignment_id):
    """
    Update an assignment's title and/or due_date.
    Returns the updated assignment or a 404 error if not found.
    """
    assignment = Assignment.query.filter_by(id=assignment_id).first()
    if assignment is None:
        return json.dumps({"error": "Assignment not found"}), 404
 
    body = request.get_json()
    if "title" in body:
        assignment.title = body["title"]
    if "due_date" in body:
        assignment.due_date = body["due_date"]
 
    db.session.commit()
    return json.dumps(assignment.serialize()), 200

# Submission routes
@app.route("/api/assignments/<int:assignment_id>/submit/", methods=["POST"])
def submit_assignment(assignment_id):
    """
    Submit an assignment as a student.
 
    Supports two request body types:
      - JSON: {"user_id": <int>, "content": "<text>"}
      - form-data: user_id=<int>, file=<uploaded file>
 
    When a file is uploaded, its content is stored in S3 and the
    returned S3 URL is saved as the submission's content field.
 
    The user must be enrolled as a student in the course that owns this assignment.
    Returns the created submission or appropriate error messages.
    """
    assignment = Assignment.query.filter_by(id=assignment_id).first()
    if assignment is None:
        return json.dumps({"error": "Assignment not found"}), 404
 
    # Determine if this is a multipart/form-data request (Tier III) or JSON (Tier II)
    uploaded_file = request.files.get("file")
    if uploaded_file is not None:
        # Form-data with file upload 
        user_id = request.form.get("user_id", type=int)
        user = User.query.filter_by(id=user_id).first()
        if user is None:
            return json.dumps({"error": "User not found"}), 404
 
        course = assignment.course
        if user not in course.students:
            return json.dumps({"error": "User does not have this assignment"}), 403
 
        # Build a unique S3 key: submissions/<assignment_id>/<user_id>/<original_filename>
        s3_key = f"submissions/{assignment_id}/{user_id}/{uploaded_file.filename}"
        try:
            content = upload_file_to_s3(uploaded_file.stream, s3_key)
        except (BotoCoreError, ClientError) as e:
            return json.dumps({"error": f"S3 upload failed: {str(e)}"}), 500
    else:
        # Plain JSON body
        body = request.get_json()
        user_id = body.get("user_id")
        content = body.get("content")
 
        user = User.query.filter_by(id=user_id).first()
        if user is None:
            return json.dumps({"error": "User not found"}), 404
 
        course = assignment.course
        if user not in course.students:
            return json.dumps({"error": "User does not have this assignment"}), 403
 
    submission = Submission(content=content, user_id=user_id, assignment_id=assignment_id)
    db.session.add(submission)
    db.session.commit()
    return json.dumps(submission.serialize()), 201
 
 
@app.route("/api/assignments/<int:assignment_id>/grade/", methods=["POST"])
def grade_assignment(assignment_id):
    """
    Grade a submission for a given assignment.
    Requires 'submission_id' and 'score' in the request body.
    Returns the updated submission or appropriate error messages.
    """
    assignment = Assignment.query.filter_by(id=assignment_id).first()
    if assignment is None:
        return json.dumps({"error": "Assignment not found"}), 404
 
    body = request.get_json()
    submission_id = body.get("submission_id")
    score = body.get("score")
 
    submission = Submission.query.filter_by(id=submission_id).first()
    if submission is None:
        return json.dumps({"error": "Submission not found"}), 404
 
    if submission.assignment_id != assignment_id:
        return json.dumps({"error": "Submission does not match this assignment"}), 400
 
    submission.score = score
    db.session.commit()
    return json.dumps(submission.serialize()), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
