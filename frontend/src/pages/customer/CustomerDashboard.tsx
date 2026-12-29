import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import api from '../../services/api';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { ShipmentRequest } from '../../types';
import { useCountUp } from '../../hooks/useCountUp';
import {
  PlusCircle,
  Compass,
  Boxes,
  FileText,
  ArrowRight,
  Ship,
  Anchor,
} from 'lucide-react';
import { FirstLoginWelcome } from './FirstLoginWelcome';

function MetricCounter({ value }: { value: number }) {
  const count = useCountUp(value, 600);
  return <span>{count.toLocaleString()}</span>;
}

export const CustomerDashboard: React.FC = () => {
  const { user } = useAuth();
  const [dashboardData, setDashboardData] = useState<{
    total_shipments: number;
    total_quotes: number;
    active_shipments: number;
    accepted_quotations: number;
    rejected_quotations: number;
    pending_customs_submissions: number;
    documents_requiring_correction: number;
    weather_alerts: number;
    unread_notifications: number;
    recent_shipments: ShipmentRequest[];
  } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchDashboard = async () => {
      try {
        const res = await api.get('/customer/dashboard');
        setDashboardData(res.data);
      } catch (err) {
        console.error('Failed to load customer dashboard', err);
      } finally {
        setLoading(false);
      }
    };
    fetchDashboard();
  }, []);

  return (
    <div className="space-y-6 font-sans">
      {/* Welcome Banner in Harbor Heritage Palette */}
      <div className="bg-harbor-900 rounded-2xl p-6 sm:p-8 text-white shadow-xl border border-harbor-800 flex flex-col md:flex-row justify-between items-start md:items-center gap-6 relative overflow-hidden">
        {/* Subtle nautical background chart texture */}
        <div className="absolute inset-0 bg-nautical-chart opacity-40 pointer-events-none" />

        <div className="relative z-10 max-w-2xl">
          <div className="flex items-center space-x-2 text-brass-400 text-xs font-mono font-bold tracking-widest uppercase mb-1.5">
            <Anchor className="w-3.5 h-3.5 text-brass-400" />
            <span>COMMERCIAL SHIPPER COMMAND CONSOLE</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Welcome back, {user?.full_name}
          </h1>
          <p className="text-sm text-harbor-200 mt-1.5 leading-relaxed">
            {user?.company_name || 'FreightQuote AI'} &bull; Review available dataset routes, compare route trade-offs, and manage customer quotations.
          </p>
        </div>

        <div className="flex items-center space-x-3 flex-shrink-0 relative z-10">
          <Link to="/customer/new-shipment">
            <Button variant="brass" size="md" className="font-bold uppercase tracking-wider text-xs">
              <PlusCircle className="w-4 h-4 mr-2" />
              New Cargo Demand
            </Button>
          </Link>
          <Link to="/customer/route-agent">
            <Button variant="secondary" size="md" className="font-bold uppercase tracking-wider text-xs">
              <Compass className="w-4 h-4 mr-2 text-brass-600" />
              Route Desk
            </Button>
          </Link>
        </div>
      </div>

      {/* KPI Cards with Count-up */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4 border-stonegrey-300 bg-white shadow-sm hover:border-stonegrey-400 transition-all">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[11px] font-bold text-harbor-500 uppercase tracking-wider font-mono">
                Total Shipments
              </div>
              <div className="text-2xl font-black text-harbor-900 mt-1 font-sans">
                {loading ? '...' : <MetricCounter value={dashboardData?.total_shipments || 0} />}
              </div>
              <div className="text-[10px] text-harbor-400 font-mono mt-0.5">Demands Registered</div>
            </div>
            <div className="p-3 bg-paper-100 text-harbor-800 rounded-xl border border-stonegrey-200">
              <Boxes className="w-5 h-5 text-harbor-700" />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-stonegrey-300 bg-white shadow-sm hover:border-stonegrey-400 transition-all">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[11px] font-bold text-harbor-500 uppercase tracking-wider font-mono">
                Issued Quotations
              </div>
              <div className="text-2xl font-black text-harbor-900 mt-1 font-sans">
                {loading ? '...' : <MetricCounter value={dashboardData?.total_quotes || 0} />}
              </div>
              <div className="text-[10px] text-harbor-400 font-mono mt-0.5">Tariff Documents</div>
            </div>
            <div className="p-3 bg-paper-100 text-harbor-800 rounded-xl border border-stonegrey-200">
              <FileText className="w-5 h-5 text-brass-600" />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-stonegrey-300 bg-white shadow-sm hover:border-stonegrey-400 transition-all">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[11px] font-bold text-harbor-500 uppercase tracking-wider font-mono">
                Active Shipments
              </div>
              <div className="text-2xl font-black text-harbor-900 mt-1 font-sans">{loading ? '...' : <MetricCounter value={dashboardData?.active_shipments || 0} />}</div>
              <div className="text-[10px] text-harbor-400 font-mono mt-0.5">Open shipment records</div>
            </div>
            <div className="p-3 bg-paper-100 text-harbor-800 rounded-xl border border-stonegrey-200">
              <Compass className="w-5 h-5 text-seagreen-600" />
            </div>
          </div>
        </Card>

        <Card className="p-4 border-stonegrey-300 bg-white shadow-sm hover:border-stonegrey-400 transition-all">
          <div className="flex items-center justify-between">
            <div>
              <div className="text-[11px] font-bold text-harbor-500 uppercase tracking-wider font-mono">
                Optimization Engine
              </div>
              <div className="text-sm font-bold text-seagreen-700 mt-2 flex items-center space-x-1.5 font-mono">
                <span className="w-2 h-2 rounded-full bg-seagreen-500 animate-pulse"></span>
                <span>{loading ? 'Loading' : `${dashboardData?.accepted_quotations || 0} accepted quotes`}</span>
              </div>
              <div className="text-[10px] text-harbor-400 font-mono mt-0.5">Deterministic Logic</div>
            </div>
            <div className="p-3 bg-paper-100 text-harbor-800 rounded-xl border border-stonegrey-200">
              <Ship className="w-5 h-5 text-harbor-700" />
            </div>
          </div>
        </Card>
      </div>

      {/* Shipment Status Lifecycle Stepper Component */}
      <Card title="Freight Brokerage Lifecycle Stepper" subtitle="Standard workflow from container demand to confirmed ocean booking">
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 pt-2 font-mono text-xs">
          <div className="p-3 bg-paper-100 rounded-xl border border-stonegrey-300 flex items-start space-x-3">
            <span className="w-6 h-6 rounded-full bg-harbor-800 text-white flex items-center justify-center text-xs font-bold flex-shrink-0">
              1
            </span>
            <div>
              <div className="font-bold text-harbor-900">Cargo Demand</div>
              <div className="text-[11px] text-harbor-500 mt-0.5">Specify origin, destination & container specs</div>
            </div>
          </div>

          <div className="p-3 bg-paper-100 rounded-xl border border-stonegrey-300 flex items-start space-x-3">
            <span className="w-6 h-6 rounded-full bg-harbor-800 text-white flex items-center justify-center text-xs font-bold flex-shrink-0">
              2
            </span>
            <div>
              <div className="font-bold text-harbor-900">Route Optimization</div>
              <div className="text-[11px] text-harbor-500 mt-0.5">Agent scores cost vs transit tradeoffs</div>
            </div>
          </div>

          <div className="p-3 bg-paper-100 rounded-xl border border-stonegrey-300 flex items-start space-x-3">
            <span className="w-6 h-6 rounded-full bg-brass-600 text-white flex items-center justify-center text-xs font-bold flex-shrink-0">
              3
            </span>
            <div>
              <div className="font-bold text-harbor-900">Broker Quotation</div>
              <div className="text-[11px] text-harbor-500 mt-0.5">Quotation issued with customer PDF export</div>
            </div>
          </div>

          <div className="p-3 bg-paper-100 rounded-xl border border-stonegrey-300 flex items-start space-x-3">
            <span className="w-6 h-6 rounded-full bg-seagreen-600 text-white flex items-center justify-center text-xs font-bold flex-shrink-0">
              4
            </span>
            <div>
              <div className="font-bold text-harbor-900">Carrier Voyage</div>
              <div className="text-[11px] text-harbor-500 mt-0.5">Bill of lading assignment & vessel manifest</div>
            </div>
          </div>
        </div>
      </Card>

      {/* Quick Actions & Recent Shipments */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <Card
            title="Recent Shipment Demands"
            subtitle="Active cargo requests registered in your brokerage pipeline"
            action={
              <Link to="/customer/shipments" className="text-xs font-bold text-brass-700 hover:text-brass-800 font-mono flex items-center">
                View All <ArrowRight className="w-3.5 h-3.5 ml-1" />
              </Link>
            }
          >
            {loading ? (
              <div className="py-8 text-center text-harbor-400 text-xs font-mono">Loading shipments...</div>
            ) : dashboardData?.recent_shipments?.length === 0 ? (
              <div className="py-8 text-center">
                <Boxes className="w-10 h-10 text-harbor-300 mx-auto mb-2" />
                <p className="text-xs text-harbor-500 font-mono">No cargo demands registered yet.</p>
                <Link to="/customer/new-shipment" className="inline-block mt-3">
                  <Button variant="brass" size="sm" className="font-bold">Register First Demand</Button>
                </Link>
              </div>
            ) : (
              <div className="divide-y divide-stonegrey-200">
                {dashboardData?.recent_shipments.map((s) => (
                  <div key={s.id} className="py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <div className="font-bold text-sm text-harbor-900 flex items-center space-x-2 font-mono">
                        <span>{s.origin}</span>
                        <ArrowRight className="w-3.5 h-3.5 text-brass-600" />
                        <span>{s.destination}</span>
                      </div>
                      <div className="text-xs text-harbor-500 mt-0.5 font-mono">
                        {s.container_quantity} x {s.container_type} &bull; {s.cargo_type} &bull; Priority: {s.priority}
                      </div>
                    </div>
                    <div className="flex items-center space-x-3">
                      <Badge variant={s.status === 'QUOTED' ? 'success' : 'slate'}>
                        {s.status}
                      </Badge>
                      <Link to={`/customer/route-agent?shipment_id=${s.id}`}>
                        <Button variant="outline" size="sm" className="font-mono text-[10px]">
                          Optimize Route
                        </Button>
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Shipment intelligence" subtitle="Live counts from your account">
            <div className="space-y-2 text-sm text-harbor-700">
              <div className="flex justify-between"><span>Accepted quotations</span><b>{dashboardData?.accepted_quotations || 0}</b></div>
              <div className="flex justify-between"><span>Rejected quotations</span><b>{dashboardData?.rejected_quotations || 0}</b></div>
              <div className="flex justify-between"><span>Customs submissions pending</span><b>{dashboardData?.pending_customs_submissions || 0}</b></div>
              <div className="flex justify-between"><span>Documents needing correction</span><b>{dashboardData?.documents_requiring_correction || 0}</b></div>
              <div className="flex justify-between"><span>Unread weather alerts</span><b>{dashboardData?.weather_alerts || 0}</b></div>
              <div className="flex justify-between"><span>Unread notifications</span><b>{dashboardData?.unread_notifications || 0}</b></div>
            </div>
            <Link to="/customer/route-agent" className="block">
              <Button variant="brass" size="sm" className="w-full font-bold uppercase tracking-wider text-xs">
                Open Route Planning Desk
              </Button>
            </Link>
          </Card>
        </div>
      </div>
      <FirstLoginWelcome />
    </div>
  );
};
