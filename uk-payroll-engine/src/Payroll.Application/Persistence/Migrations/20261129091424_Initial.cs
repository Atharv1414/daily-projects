using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace Payroll.Application.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class Initial : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "Audit",
                columns: table => new
                {
                    Id = table.Column<long>(type: "INTEGER", nullable: false)
                        .Annotation("Sqlite:Autoincrement", true),
                    RunId = table.Column<Guid>(type: "TEXT", nullable: false),
                    Action = table.Column<string>(type: "TEXT", maxLength: 32, nullable: false),
                    Actor = table.Column<string>(type: "TEXT", maxLength: 64, nullable: false),
                    At = table.Column<DateTimeOffset>(type: "TEXT", nullable: false),
                    Detail = table.Column<string>(type: "TEXT", maxLength: 400, nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Audit", x => x.Id);
                });

            migrationBuilder.CreateTable(
                name: "PensionSchemes",
                columns: table => new
                {
                    Id = table.Column<int>(type: "INTEGER", nullable: false)
                        .Annotation("Sqlite:Autoincrement", true),
                    Name = table.Column<string>(type: "TEXT", maxLength: 80, nullable: false),
                    Method = table.Column<string>(type: "TEXT", maxLength: 20, nullable: false),
                    EmployeeRate = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployerRate = table.Column<decimal>(type: "TEXT", nullable: false),
                    QualifyingEarningsBasis = table.Column<bool>(type: "INTEGER", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_PensionSchemes", x => x.Id);
                });

            migrationBuilder.CreateTable(
                name: "Runs",
                columns: table => new
                {
                    Id = table.Column<Guid>(type: "TEXT", nullable: false),
                    TaxYear = table.Column<int>(type: "INTEGER", nullable: false),
                    Frequency = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    Period = table.Column<int>(type: "INTEGER", nullable: false),
                    PayDate = table.Column<DateOnly>(type: "TEXT", nullable: false),
                    Status = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    IdempotencyKey = table.Column<string>(type: "TEXT", maxLength: 64, nullable: false),
                    CreatedBy = table.Column<string>(type: "TEXT", maxLength: 64, nullable: false),
                    CalculatedBy = table.Column<string>(type: "TEXT", maxLength: 64, nullable: true),
                    ApprovedBy = table.Column<string>(type: "TEXT", maxLength: 64, nullable: true),
                    CreatedAt = table.Column<DateTimeOffset>(type: "TEXT", nullable: false),
                    FinalisedAt = table.Column<DateTimeOffset>(type: "TEXT", nullable: true),
                    Version = table.Column<int>(type: "INTEGER", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Runs", x => x.Id);
                });

            migrationBuilder.CreateTable(
                name: "Employees",
                columns: table => new
                {
                    Id = table.Column<int>(type: "INTEGER", nullable: false)
                        .Annotation("Sqlite:Autoincrement", true),
                    PayrollNumber = table.Column<string>(type: "TEXT", maxLength: 16, nullable: false),
                    FullName = table.Column<string>(type: "TEXT", maxLength: 120, nullable: false),
                    DateOfBirth = table.Column<DateOnly>(type: "TEXT", nullable: false),
                    NiNumber = table.Column<string>(type: "TEXT", maxLength: 9, nullable: false),
                    TaxCode = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    NiCategory = table.Column<string>(type: "TEXT", maxLength: 1, nullable: false),
                    IsDirector = table.Column<bool>(type: "INTEGER", nullable: false),
                    IsApprentice = table.Column<bool>(type: "INTEGER", nullable: false),
                    Frequency = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    AnnualSalary = table.Column<decimal>(type: "TEXT", nullable: false),
                    WeeklyHours = table.Column<decimal>(type: "TEXT", nullable: false),
                    StudentLoans = table.Column<string>(type: "TEXT", maxLength: 64, nullable: false),
                    PensionSchemeId = table.Column<int>(type: "INTEGER", nullable: true),
                    PensionOptedOut = table.Column<bool>(type: "INTEGER", nullable: false),
                    PensionOptedIn = table.Column<bool>(type: "INTEGER", nullable: false),
                    StartDate = table.Column<DateOnly>(type: "TEXT", nullable: false),
                    LeaveDate = table.Column<DateOnly>(type: "TEXT", nullable: true),
                    PreviousTaxablePay = table.Column<decimal>(type: "TEXT", nullable: false),
                    PreviousTax = table.Column<decimal>(type: "TEXT", nullable: false),
                    PreviousEmploymentTaxYear = table.Column<int>(type: "INTEGER", nullable: false),
                    Version = table.Column<int>(type: "INTEGER", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Employees", x => x.Id);
                    table.ForeignKey(
                        name: "FK_Employees_PensionSchemes_PensionSchemeId",
                        column: x => x.PensionSchemeId,
                        principalTable: "PensionSchemes",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                });

            migrationBuilder.CreateTable(
                name: "Adjustments",
                columns: table => new
                {
                    Id = table.Column<int>(type: "INTEGER", nullable: false)
                        .Annotation("Sqlite:Autoincrement", true),
                    RunId = table.Column<Guid>(type: "TEXT", nullable: false),
                    EmployeeId = table.Column<int>(type: "INTEGER", nullable: false),
                    Kind = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    Description = table.Column<string>(type: "TEXT", maxLength: 120, nullable: false),
                    Amount = table.Column<decimal>(type: "TEXT", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Adjustments", x => x.Id);
                    table.ForeignKey(
                        name: "FK_Adjustments_Employees_EmployeeId",
                        column: x => x.EmployeeId,
                        principalTable: "Employees",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_Adjustments_Runs_RunId",
                        column: x => x.RunId,
                        principalTable: "Runs",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "Payslips",
                columns: table => new
                {
                    Id = table.Column<int>(type: "INTEGER", nullable: false)
                        .Annotation("Sqlite:Autoincrement", true),
                    RunId = table.Column<Guid>(type: "TEXT", nullable: false),
                    EmployeeId = table.Column<int>(type: "INTEGER", nullable: false),
                    PayrollNumber = table.Column<string>(type: "TEXT", maxLength: 16, nullable: false),
                    TaxCode = table.Column<string>(type: "TEXT", maxLength: 12, nullable: false),
                    NiCategory = table.Column<string>(type: "TEXT", maxLength: 1, nullable: false),
                    WorkerCategory = table.Column<string>(type: "TEXT", maxLength: 24, nullable: false),
                    Gross = table.Column<decimal>(type: "TEXT", nullable: false),
                    SalarySacrifice = table.Column<decimal>(type: "TEXT", nullable: false),
                    TaxablePay = table.Column<decimal>(type: "TEXT", nullable: false),
                    Tax = table.Column<decimal>(type: "TEXT", nullable: false),
                    NiableEarnings = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployeeNi = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployerNi = table.Column<decimal>(type: "TEXT", nullable: false),
                    StudentLoan = table.Column<decimal>(type: "TEXT", nullable: false),
                    PostgraduateLoan = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployeePension = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployerPension = table.Column<decimal>(type: "TEXT", nullable: false),
                    NetPay = table.Column<decimal>(type: "TEXT", nullable: false),
                    RegulatoryLimitApplied = table.Column<bool>(type: "INTEGER", nullable: false),
                    Workings = table.Column<string>(type: "TEXT", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_Payslips", x => x.Id);
                    table.ForeignKey(
                        name: "FK_Payslips_Employees_EmployeeId",
                        column: x => x.EmployeeId,
                        principalTable: "Employees",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                    table.ForeignKey(
                        name: "FK_Payslips_Runs_RunId",
                        column: x => x.RunId,
                        principalTable: "Runs",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateTable(
                name: "YearToDate",
                columns: table => new
                {
                    EmployeeId = table.Column<int>(type: "INTEGER", nullable: false),
                    TaxYear = table.Column<int>(type: "INTEGER", nullable: false),
                    Gross = table.Column<decimal>(type: "TEXT", nullable: false),
                    TaxablePay = table.Column<decimal>(type: "TEXT", nullable: false),
                    Tax = table.Column<decimal>(type: "TEXT", nullable: false),
                    NiableEarnings = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployeeNi = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployerNi = table.Column<decimal>(type: "TEXT", nullable: false),
                    StudentLoan = table.Column<decimal>(type: "TEXT", nullable: false),
                    PostgraduateLoan = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployeePension = table.Column<decimal>(type: "TEXT", nullable: false),
                    EmployerPension = table.Column<decimal>(type: "TEXT", nullable: false),
                    LastPeriod = table.Column<int>(type: "INTEGER", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_YearToDate", x => new { x.EmployeeId, x.TaxYear });
                    table.ForeignKey(
                        name: "FK_YearToDate_Employees_EmployeeId",
                        column: x => x.EmployeeId,
                        principalTable: "Employees",
                        principalColumn: "Id",
                        onDelete: ReferentialAction.Restrict);
                });

            migrationBuilder.CreateIndex(
                name: "IX_Adjustments_EmployeeId",
                table: "Adjustments",
                column: "EmployeeId");

            migrationBuilder.CreateIndex(
                name: "IX_Adjustments_RunId_EmployeeId",
                table: "Adjustments",
                columns: new[] { "RunId", "EmployeeId" });

            migrationBuilder.CreateIndex(
                name: "IX_Audit_RunId",
                table: "Audit",
                column: "RunId");

            migrationBuilder.CreateIndex(
                name: "IX_Employees_Frequency_StartDate",
                table: "Employees",
                columns: new[] { "Frequency", "StartDate" });

            migrationBuilder.CreateIndex(
                name: "IX_Employees_NiNumber",
                table: "Employees",
                column: "NiNumber",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_Employees_PayrollNumber",
                table: "Employees",
                column: "PayrollNumber",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_Employees_PensionSchemeId",
                table: "Employees",
                column: "PensionSchemeId");

            migrationBuilder.CreateIndex(
                name: "IX_Payslips_EmployeeId",
                table: "Payslips",
                column: "EmployeeId");

            migrationBuilder.CreateIndex(
                name: "IX_Payslips_RunId_EmployeeId",
                table: "Payslips",
                columns: new[] { "RunId", "EmployeeId" },
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_Runs_IdempotencyKey",
                table: "Runs",
                column: "IdempotencyKey",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_Runs_TaxYear_Frequency_Period",
                table: "Runs",
                columns: new[] { "TaxYear", "Frequency", "Period" },
                unique: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "Adjustments");

            migrationBuilder.DropTable(
                name: "Audit");

            migrationBuilder.DropTable(
                name: "Payslips");

            migrationBuilder.DropTable(
                name: "YearToDate");

            migrationBuilder.DropTable(
                name: "Runs");

            migrationBuilder.DropTable(
                name: "Employees");

            migrationBuilder.DropTable(
                name: "PensionSchemes");
        }
    }
}
