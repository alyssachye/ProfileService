USE ProfileServiceDB;
GO

-- 1. Create CW2 Schema
CREATE SCHEMA CW2;
GO

-- 2. Create Parent Tables
CREATE TABLE CW2.Locations (
    LocationID INT IDENTITY(1,1) PRIMARY KEY,
    City VARCHAR(50) NOT NULL,
    Region VARCHAR(50) NOT NULL
);

CREATE TABLE CW2.Activities (
    ActivityID INT IDENTITY(1,1) PRIMARY KEY,
    ActivityName VARCHAR(100) NOT NULL
);

-- 3. Create Users Table (Refined for CW2 user stories)
CREATE TABLE CW2.Users (
    UserID INT IDENTITY(1,1) PRIMARY KEY,
    Username VARCHAR(50) NOT NULL UNIQUE,
    Email VARCHAR(100) NULL,
    Role VARCHAR(30) NOT NULL DEFAULT 'General User',
    LocationID INT NULL,
    TotalDistanceKm DECIMAL(6,2) NOT NULL DEFAULT 0.00,
    CompletedTrailsCount INT NOT NULL DEFAULT 0,
    FOREIGN KEY (LocationID) REFERENCES CW2.Locations(LocationID)
);
CREATE UNIQUE INDEX UX_Users_Email ON CW2.Users(Email) WHERE Email IS NOT NULL;

-- 4. Create Linked & Child Tables (with ON DELETE CASCADE)
CREATE TABLE CW2.UserActivities (
    UserID INT NOT NULL,
    ActivityID INT NOT NULL,
    PRIMARY KEY (UserID, ActivityID),
    FOREIGN KEY (UserID) REFERENCES CW2.Users(UserID) ON DELETE CASCADE,
    FOREIGN KEY (ActivityID) REFERENCES CW2.Activities(ActivityID) ON DELETE CASCADE
);

CREATE TABLE CW2.SavedTrails (
    SavedTrailID INT IDENTITY(1,1) PRIMARY KEY,
    UserID INT NOT NULL,
    TrailName VARCHAR(100) NOT NULL,
    DateSaved DATETIME NOT NULL DEFAULT GETDATE(),
    FOREIGN KEY (UserID) REFERENCES CW2.Users(UserID) ON DELETE CASCADE
);

-- 5. Create Log Table & Trigger (Carried over from CW1)
CREATE TABLE CW2.UserLog (
    LogID INT IDENTITY(1,1) PRIMARY KEY,
    Username VARCHAR(50) NOT NULL,
    AdditionalInfo VARCHAR(150) NOT NULL,
    DateAdded DATETIME DEFAULT GETDATE()
);
GO

CREATE TRIGGER CW2.trg_LogNewUser
ON CW2.Users
AFTER INSERT
AS
BEGIN
    INSERT INTO CW2.UserLog (Username, AdditionalInfo, DateAdded)
    SELECT 
        Username,
        'Role: ' + Role + ' | Email: ' + ISNULL(Email, 'Not Provided'),
        GETDATE()
    FROM inserted;
END;
GO

-- 6. Create UserProfileView (Updated with LEFT JOIN for nullable LocationID)
CREATE VIEW CW2.UserProfileView AS
SELECT 
    u.UserID,
    u.Username,
    u.Email,
    u.Role,
    u.TotalDistanceKm,
    u.CompletedTrailsCount,
    l.City,
    l.Region
FROM CW2.Users u
LEFT JOIN CW2.Locations l ON u.LocationID = l.LocationID;
GO

-- 7. CRUD Stored Procedures for Users
CREATE PROCEDURE CW2.CreateUser
    @Username VARCHAR(50),
    @Email VARCHAR(100) = NULL,
    @Role VARCHAR(30) = 'General User',
    @LocationID INT = NULL
AS
BEGIN
    INSERT INTO CW2.Users (Username, Email, Role, LocationID)
    VALUES (@Username, @Email, @Role, @LocationID);
    SELECT SCOPE_IDENTITY() AS NewUserID;
END;
GO

CREATE PROCEDURE CW2.ReadAllUsers
AS
BEGIN
    SELECT * FROM CW2.UserProfileView;
END;
GO

CREATE PROCEDURE CW2.ReadUserById
    @UserID INT
AS
BEGIN
    SELECT * FROM CW2.UserProfileView WHERE UserID = @UserID;
END;
GO

CREATE PROCEDURE CW2.UpdateUser
    @UserID INT,
    @Username VARCHAR(50),
    @Email VARCHAR(100) = NULL,
    @Role VARCHAR(30) = NULL,
    @LocationID INT = NULL
AS
BEGIN
    UPDATE CW2.Users
    SET Username = @Username,
        Email = @Email,
        Role = ISNULL(@Role, Role),
        LocationID = @LocationID
    WHERE UserID = @UserID;
END;
GO

CREATE PROCEDURE CW2.DeleteUser
    @UserID INT
AS
BEGIN
    DELETE FROM CW2.Users WHERE UserID = @UserID;
END;
GO

-- 8. Insert Demo Data
INSERT INTO CW2.Locations (City, Region) VALUES
('Batu Kawan', 'Penang'),
('Kulim', 'Kedah'),
('Nibong Tebal', 'Penang');

INSERT INTO CW2.Activities (ActivityName) VALUES
('Hiking'),
('Cycling'),
('Walking');

INSERT INTO CW2.Users (Username, Email, Role, LocationID, TotalDistanceKm, CompletedTrailsCount) VALUES
('Grace Hopper', 'grace@plymouth.ac.uk', 'Administrator', 1, 42.50, 5),
('Tim Berners-Lee', 'tim@plymouth.ac.uk', 'General User', 2, 18.20, 2),
('Ada Lovelace', 'ada@plymouth.ac.uk', 'General User', 3, 64.00, 8);

INSERT INTO CW2.UserActivities (UserID, ActivityID) VALUES
(1, 1), (1, 2), (2, 3), (3, 1), (3, 3);

INSERT INTO CW2.SavedTrails (UserID, TrailName) VALUES
(1, 'Penang Hill Heritage Trail'),
(2, 'Sedim Tree Top Walk'),
(3, 'Batu Kawan Coastal Loop');
GO